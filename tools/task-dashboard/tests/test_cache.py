"""cache.py: a task whose files keep their signature is not read again; any change outside repos/ is."""
import os
import shutil

import pytest
from conftest import write

import cache
import state
from lib import yamlio

ALPHA = "tasks/skills/2026-11-12-0900-alpha/"
BETA = "tasks/skills/2026-11-14-0900-beta/"


@pytest.fixture
def parses(monkeypatch):
    """Every YAML parse, through the one loader every read uses: the file's path, or "<text>" and the text parsed
    (a Markdown frontmatter has no path)."""
    seen = []
    real = yamlio.load_text

    def counting(source):
        name = getattr(source, "name", None)
        seen.append(name or "<text>" + (source if isinstance(source, str) else ""))
        return real(source)

    monkeypatch.setattr(yamlio, "load_text", counting)
    return seen


@pytest.fixture
def two_tasks(home):
    """The shared home plus a second current task, beta, copied from alpha with its own title."""
    shutil.copytree(os.path.join(str(home), ALPHA), os.path.join(str(home), BETA))
    readme = os.path.join(str(home), BETA, "README.md")
    with open(readme, encoding="utf-8") as fh:
        text = fh.read()
    write(home, BETA + "README.md", text.replace('"Alpha task"', '"Beta task"').replace("alpha", "beta"))
    return home


def rows_by_id(home):
    return {row["id"]: row for row in state.snapshot(str(home))["tasks"]}


def touch_later(path):
    """Move a file's mtime a second ahead, so a write that keeps the size still changes the signature."""
    st = os.stat(path)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))


def test_unchanged_snapshot_parses_nothing(two_tasks, parses):
    first = rows_by_id(two_tasks)
    assert parses, "the first snapshot reads the tasks"
    parses.clear()
    second = rows_by_id(two_tasks)
    assert parses == []
    assert second == first


def test_changed_file_rebuilds_only_its_task(two_tasks, parses):
    rows_by_id(two_tasks)
    assert any("Beta task" in p for p in parses), "beta's README frontmatter is parsed with its text"
    path = os.path.join(str(two_tasks), ALPHA, "decisions", "D-01-how.yaml")
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    write(two_tasks, ALPHA + "decisions/D-01-how.yaml", text.replace('"How it works"', '"How it really works"'))
    parses.clear()
    rows = rows_by_id(two_tasks)
    assert parses
    assert not [p for p in parses if os.sep + "2026-11-14-0900-beta" + os.sep in p or "Beta task" in p]
    assert rows["2026-11-12-0900-alpha"]["step"]["reason"] == "D-01 is open"

    write(two_tasks, ALPHA + "decisions/D-02-new.yaml", "id: D-02\ntitle: \"New\"\nstatus: open\n"
          "date: 2026-11-12\nborn_from: [D-01]\ndiscuss_with: [me]\nquestion: \"And?\"\n")
    assert rows_by_id(two_tasks)["2026-11-12-0900-alpha"]["decisions"] == {"open": 2, "proposed": 0}
    os.remove(os.path.join(str(two_tasks), ALPHA, "decisions", "D-02-new.yaml"))
    assert rows_by_id(two_tasks)["2026-11-12-0900-alpha"]["decisions"] == {"open": 1, "proposed": 0}


def test_same_size_edit_with_new_mtime_shows(home):
    rows_by_id(home)
    path = os.path.join(str(home), ALPHA, "journal.yaml")
    write(home, ALPHA + "journal.yaml", "{}\n")  # "[]\n" and "{}\n" have the same size
    touch_later(path)
    assert rows_by_id(home)["2026-11-12-0900-alpha"]["last_note"] is None
    write(home, ALPHA + "journal.yaml", '- {id: J-001, date: 2026-11-12, type: start, text: "go"}\n')
    assert rows_by_id(home)["2026-11-12-0900-alpha"]["last_note"]["text"] == "go"


def test_size_change_with_the_same_mtime_shows(home):
    rows_by_id(home)
    path = os.path.join(str(home), ALPHA, "journal.yaml")
    before = os.stat(path)
    write(home, ALPHA + "journal.yaml", '- {id: J-001, date: 2026-11-12, type: start, text: "go"}\n')
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert rows_by_id(home)["2026-11-12-0900-alpha"]["last_note"]["text"] == "go"


def test_evidence_file_is_in_the_signature(home):
    v01 = os.path.join(str(home), ALPHA, "validations", "V-01-works.yaml")
    with open(v01, encoding="utf-8") as fh:
        text = fh.read()
    write(home, ALPHA + "validations/V-01-works.yaml", text + "attachments: [shot.png]\n")
    assert rows_by_id(home)["2026-11-12-0900-alpha"]["counts"]["failures"] == 1
    write(home, ALPHA + "validations/evidence/shot.png", "not really a png\n")
    assert rows_by_id(home)["2026-11-12-0900-alpha"]["counts"]["failures"] == 0


def test_task_page_is_kept_until_a_file_changes(home, parses):
    first = state.task_detail(str(home), "skills", "2026-11-12-0900-alpha")
    parses.clear()
    second = state.task_detail(str(home), "skills", "2026-11-12-0900-alpha")
    assert parses == []
    assert second == first
    write(home, ALPHA + "pending.yaml", '- id: P-1\n  status: open\n  with: [ana]\n  action: "ask"\n')
    third = state.task_detail(str(home), "skills", "2026-11-12-0900-alpha")
    assert [p["id"] for p in third["pending"]] == ["P-1"]
    assert third["row"]["pending_open"] == 1


def test_broken_task_keeps_its_error_until_fixed(home, parses):
    broken = "tasks/skills/2026-11-13-0900-broken/"
    write(home, broken + "acs.yaml", "- id: [unclosed\n")
    assert "is not valid YAML" in rows_by_id(home)["2026-11-13-0900-broken"]["error"]
    parses.clear()
    assert "is not valid YAML" in rows_by_id(home)["2026-11-13-0900-broken"]["error"]
    assert parses == []
    shutil.rmtree(os.path.join(str(home), broken))
    shutil.copytree(os.path.join(str(home), ALPHA), os.path.join(str(home), broken))
    row = rows_by_id(home)["2026-11-13-0900-broken"]
    assert row["error"] is None and row["title"] == "Alpha task"


def test_worktree_change_keeps_the_entry(home, parses):
    write(home, ALPHA + "repos/skills/file.txt", "one\n")
    rows_by_id(home)
    write(home, ALPHA + "repos/skills/file.txt", "two lines\nnow\n")
    write(home, ALPHA + "repos/skills/new.yaml", "a: 1\n")
    parses.clear()
    rows_by_id(home)
    assert parses == []


def test_removed_task_leaves_snapshot_and_cache(two_tasks):
    rows_by_id(two_tasks)
    beta = os.path.join(str(two_tasks), BETA)
    assert cache.holds(beta)
    shutil.rmtree(beta)
    assert "2026-11-14-0900-beta" not in rows_by_id(two_tasks)
    assert not cache.holds(beta)


def test_reset_reads_every_task_again(two_tasks, parses):
    rows_by_id(two_tasks)
    cache.reset()
    parses.clear()
    rows_by_id(two_tasks)
    for task in ("2026-11-12-0900-alpha", "2026-11-14-0900-beta"):
        assert any(os.sep + task + os.sep in p for p in parses), task
