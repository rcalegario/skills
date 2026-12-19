"""Tests for flow.py. Run: python -m pytest <skill-dir>/scripts -q"""
import argparse
import os
import re
import shutil
import subprocess
import sys

import datetime

import pytest
import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import flow  # noqa: E402
from lib import fakegit, gitutil  # noqa: E402  (flow.py puts the repo root on the path)

FEATURE = """\
id: demo
title: Demo feature
size: M
status: approved   # keep this comment
approved:
  spec: 2026-11-10
  tasks: 2026-11-10
base: abc1234
test: echo suite
acceptance:
  - id: AC1
    text: WHEN X THEN Y happens.
  - id: AC2
    text: WHEN Z THEN W happens.
tasks:
  - id: T1
    title: First
    covers: [AC1]
    blocked_by: []
    verify: echo ok
    commit: "feat: do the first thing"
    status: todo   # task comment
  - id: T2
    title: Second
    covers: [AC2]
    blocked_by: [T1]
    verify: echo ok
    commit: "feat: do the second thing"
    status: todo
checks:
  - ac: AC1
    test: "test_demo.py > first"
    status: pending
  - ac: AC2
    manual: "Click the button and read the message"
    status: pending
"""

SPEC = "# Demo feature\n\n## Problem\n\nSomething hurts.\n"


def git(root, *args):
    """Real git, with the identity on the command line: no test runs `git config`."""
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com"] + list(args),
                   cwd=str(root), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def write_feature(folder, text=FEATURE, spec=SPEC):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "feature.yaml").write_text(text)
    if spec is not None:
        (folder / "spec.md").write_text(spec)


# The fake git of the running test, which init_repo and commit_in build history in.
INSTALLED = {"fake": None}


@pytest.fixture
def fake(monkeypatch):
    """A fake git behind lib/gitutil.py (TESTING.md): no test process starts git."""
    fake = fakegit.install(monkeypatch)
    monkeypatch.setitem(INSTALLED, "fake", fake)
    return fake


def write_files(root, files):
    for name, content in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(content)


def init_repo(root, files):
    """A fake repository at `root` tracking `files` ({path: content}), with one commit."""
    write_files(root, files)
    INSTALLED["fake"].init(root, list(files))


# Files of the one real repository the tests that check git itself copy (TESTING.md).
REAL_FILES = {"code.txt": "v1\n", "f.txt": "v1\n", "tasks/mine/notes.md": "v1\n",
              "tasks/other/notes.md": "v1\n", "todo.md": "v1\n"}


@pytest.fixture(scope="session")
def real_template(tmp_path_factory):
    """A real git repository built once per session, holding REAL_FILES in one commit."""
    root = tmp_path_factory.mktemp("real-template")
    write_files(root, REAL_FILES)
    git(root, "init", "-q")
    git(root, "add", ".")
    git(root, "commit", "-qm", "init")
    return root


@pytest.fixture
def real_copy(real_template, tmp_path_factory):
    """`real_copy()` is a new copy of the session's real repository."""
    def copy():
        root = tmp_path_factory.mktemp("real")
        shutil.copytree(str(real_template), str(root), dirs_exist_ok=True)
        return root
    return copy


@pytest.fixture
def repo(tmp_path, fake):
    init_repo(tmp_path, {".gitignore": ".specs/\n", "code.txt": "v1\n"})
    write_feature(tmp_path / ".specs" / "features" / "demo")
    return tmp_path


@pytest.fixture
def real_repo(real_copy):
    """`repo` on a copy of the real repository, for a test that checks git itself."""
    root = real_copy()
    write_feature(root / ".specs" / "features" / "demo")
    return root


SUBJECTS = {"T1": "feat: do the first thing", "T2": "feat: do the second thing"}


def commit(root, content, task="T1"):
    """Commit a change with the subject of the task it delivers (FEATURE's commit message)."""
    return commit_in(root, "code.txt", content, SUBJECTS[task])


def run(root, *args):
    return flow.main(["--root", str(root)] + list(args))


def feature(root):
    return root / ".specs" / "features" / "demo" / "feature.yaml"


def data(root):
    return yaml.safe_load(feature(root).read_text())


def check_output(root, capsys, text=None):
    if text is not None:
        feature(root).write_text(text)
    capsys.readouterr()
    code = run(root, "check", "demo")
    return code, capsys.readouterr().out


# ---------------------------------------------------------------- check

def test_valid_feature_passes(repo):
    assert run(repo, "check", "demo") == 0


@pytest.mark.parametrize("old,new,expected", [
    ("covers: [AC2]", "covers: [AC1]", "criterion AC2 is not covered"),
    ("blocked_by: [T1]", "blocked_by: [T9]", "unknown task T9"),
    ("blocked_by: []", "blocked_by: [T2]", "cycle"),
    ("status: todo   # task comment", "status: done", "T1 is done without a 'sha'"),
    ("status: todo   # task comment", "status: done\n    sha: deadbee", "not in this repository"),
    ("  spec: 2026-11-10\n", "", "needs approved.spec"),
    ("base: abc1234\n", "", "needs 'base'"),
    ("covers: [AC1]", "covers: [AC7]", "unknown criterion AC7"),
    ("size: M", "size: XL", "'size' must be"),
    ("  - id: AC2\n    text: WHEN Z THEN W happens.", "  - id: AC1\n    text: dup", "acceptance id AC1 is duplicated"),
    ('    commit: "feat: do the first thing"\n', "", "T1 needs a 'commit' message"),
    ("status: todo   # task comment", "status: started", "T1 status must be one of"),
    ("  - ac: AC2\n    manual: \"Click the button and read the message\"\n    status: pending\n", "",
     "criterion AC2 has no check"),
    ("  - ac: AC2\n", "  - ac: AC9\n", "check for unknown criterion AC9"),
    ('    manual: "Click', '    test: "x > y"\n    manual: "Click', "exactly one of 'test' or 'manual'"),
    ("    status: pending\n  - ac: AC2", "    status: ok\n  - ac: AC2", "check AC1 status must be one of"),
    ("test: echo suite\n", "", "'test' (the suite command) is required"),
])
def test_check_rejects(repo, capsys, old, new, expected):
    assert FEATURE.count(old) == 1, old
    code, out = check_output(repo, capsys, FEATURE.replace(old, new))
    assert code == 1
    assert expected in out, out


def test_check_allows_all_manual_checks_without_suite(repo):
    text = FEATURE.replace("test: echo suite\n", "").replace('test: "test_demo.py > first"', 'manual: "Look"')
    feature(repo).write_text(text)
    assert run(repo, "check", "demo") == 0


def test_check_needs_spec_md_once_approved(repo, capsys):
    (feature(repo).parent / "spec.md").unlink()
    code, out = check_output(repo, capsys)
    assert code == 1 and "spec.md" in out


def test_check_rejects_todo_left_in_spec_md(repo, capsys):
    (feature(repo).parent / "spec.md").write_text(SPEC + "\n## Out of scope\n\n- TODO: fill\n")
    code, out = check_output(repo, capsys)
    assert code == 1 and "TODO" in out


def test_check_rejects_finding_without_task_or_reason(repo, capsys):
    text = FEATURE + "review:\n  findings:\n    - text: a\n      action: fix\n    - text: b\n      action: wontfix\n"
    code, out = check_output(repo, capsys, text)
    assert "fix without an existing 'task'" in out
    assert "wontfix without a 'reason'" in out


def test_done_status_needs_every_check_passed(repo, capsys):
    sha1 = commit(repo, "a\n")
    assert run(repo, "set", "demo", "T1", "verifying") == 0
    commit(repo, "b\n", "T2")
    assert run(repo, "set", "demo", "T2", "verifying") == 0
    text = feature(repo).read_text().replace("status: building", "status: done") + "review:\n  findings: []\n"
    code, out = check_output(repo, capsys, text)
    assert code == 1 and "check AC1 is pending" in out
    passed = text.replace("status: pending", "status: pass").replace("status: verifying", "status: done")
    code, out = check_output(repo, capsys, passed)
    assert code == 0, out
    assert sha1


# ---------------------------------------------------------------- approve

DRAFT_M = FEATURE.replace("status: approved   # keep this comment", "status: draft   # keep this comment").replace(
    "approved:\n  spec: 2026-11-10\n  tasks: 2026-11-10\nbase: abc1234\n", "")


def head(root):
    return gitutil.head_sha(str(root))


def test_approve_m_spec_approves_both_and_records_base(repo):
    feature(repo).write_text(DRAFT_M)
    assert run(repo, "approve", "demo", "spec") == 0
    d = data(repo)
    today = datetime.date.today()
    assert d["approved"] == {"spec": today, "tasks": today}
    assert d["status"] == "approved"
    assert str(d["base"]) == head(repo)
    assert "status: approved   # keep this comment" in feature(repo).read_text()
    assert run(repo, "check", "demo") == 0


def test_approve_m_refuses_tasks_step(repo):
    feature(repo).write_text(DRAFT_M)
    assert run(repo, "approve", "demo", "tasks") == 1
    assert data(repo)["status"] == "draft"


def test_approve_l_in_two_steps(repo):
    draft = DRAFT_M.replace("size: M", "size: L")
    spec_only = draft[:draft.index("tasks:\n")]
    feature(repo).write_text(spec_only)
    assert run(repo, "approve", "demo", "tasks") == 1          # spec first
    assert run(repo, "approve", "demo", "spec") == 0
    d = data(repo)
    assert d["approved"]["spec"] == datetime.date.today() and not d["approved"].get("tasks")
    assert d["status"] == "draft"
    feature(repo).write_text(feature(repo).read_text() + draft[draft.index("tasks:\n"):])
    assert run(repo, "approve", "demo", "tasks") == 0
    d = data(repo)
    assert d["approved"]["tasks"] == datetime.date.today() and d["status"] == "approved"
    assert str(d["base"]) == head(repo)


def test_approve_by_judge_records_the_step(repo, capsys):
    feature(repo).write_text(DRAFT_M)
    assert run(repo, "approve", "demo", "spec", "--by", "judge") == 0
    assert data(repo)["approved"]["by"] == {"spec": "judge", "tasks": "judge"}
    assert run(repo, "check", "demo") == 0
    for by in ([], ["--by", "user"]):
        feature(repo).write_text(DRAFT_M)
        assert run(repo, "approve", "demo", "spec", *by) == 0
        assert "by" not in data(repo)["approved"]
    draft = DRAFT_M.replace("size: M", "size: L")
    feature(repo).write_text(draft)
    assert run(repo, "approve", "demo", "spec") == 0
    assert run(repo, "approve", "demo", "tasks", "--by", "judge") == 0
    assert data(repo)["approved"]["by"] == {"tasks": "judge"}
    feature(repo).write_text(draft)
    assert run(repo, "approve", "demo", "spec", "--by", "judge") == 0
    assert run(repo, "approve", "demo", "tasks", "--by", "judge") == 0
    assert data(repo)["approved"]["by"] == {"spec": "judge", "tasks": "judge"}
    assert run(repo, "check", "demo") == 0
    feature(repo).write_text(feature(repo).read_text().replace("tasks: judge}", "tasks: me}"))
    assert run(repo, "check", "demo") == 1
    assert "approved.by.tasks must be one of user, judge" in capsys.readouterr().out


def test_approve_refuses_when_check_fails(repo, capsys):
    feature(repo).write_text(DRAFT_M.replace("covers: [AC2]", "covers: [AC1]"))
    assert run(repo, "approve", "demo", "spec") == 1
    assert "AC2 is not covered" in capsys.readouterr().out
    assert data(repo)["status"] == "draft"


# ---------------------------------------------------------------- set task

def test_set_doing_moves_feature_to_building(repo):
    assert run(repo, "set", "demo", "T1", "doing") == 0
    d = data(repo)
    assert d["tasks"][0]["status"] == "doing" and d["status"] == "building"
    assert "status: doing   # task comment" in feature(repo).read_text()
    assert run(repo, "check", "demo") == 0


def test_set_verifying_records_head_keeps_comments_and_moves_to_building(repo):
    sha = commit(repo, "v2\n")
    assert run(repo, "set", "demo", "T1", "verifying") == 0
    text = feature(repo).read_text()
    d = yaml.safe_load(text)
    t1 = d["tasks"][0]
    assert t1["status"] == "verifying" and str(t1["sha"]) == sha
    assert t1["commit"] == "feat: do the first thing"
    assert d["status"] == "building"
    assert "status: building   # keep this comment" in text
    assert "status: verifying   # task comment" in text
    assert d["tasks"][1]["status"] == "todo"
    assert run(repo, "check", "demo") == 0


def test_set_verifying_refuses_a_head_of_another_subject(repo, capsys):
    sha = commit(repo, "v2\n", "T2")
    capsys.readouterr()
    assert run(repo, "set", "demo", "T1", "verifying") == 1
    out = capsys.readouterr().out
    assert "feat: do the second thing" in out and "feat: do the first thing" in out
    assert "--commit <sha>" in out
    assert data(repo)["tasks"][0]["status"] == "todo"
    assert run(repo, "set", "demo", "T1", "verifying", "--commit", sha) == 0


def test_set_verifying_quotes_the_sha_so_yaml_keeps_it_a_string(repo):
    sha = commit(repo, "v2\n")
    assert run(repo, "set", "demo", "T1", "verifying") == 0
    assert '    sha: "%s"\n' % sha in feature(repo).read_text()


def test_set_verifying_refuses_uncommitted_code(repo):
    (repo / "code.txt").write_text("dirty\n")
    assert run(repo, "set", "demo", "T1", "verifying") == 1
    assert data(repo)["tasks"][0]["status"] == "todo"


@pytest.mark.parametrize("state", ["doing", "verifying"])
def test_set_task_refuses_blocked_task(repo, state):
    commit(repo, "v2\n")
    assert run(repo, "set", "demo", "T2", state) == 1


def test_set_verifying_refuses_same_commit_twice(repo):
    commit(repo, "v2\n")
    assert run(repo, "set", "demo", "T1", "verifying") == 0
    assert run(repo, "set", "demo", "T2", "verifying") == 1


@pytest.mark.parametrize("state", ["doing", "verifying"])
def test_set_task_refuses_before_approval(repo, state):
    feature(repo).write_text(DRAFT_M)
    commit(repo, "v2\n")
    assert run(repo, "set", "demo", "T1", state) == 1


def test_set_verifying_with_explicit_commit_for_resume(repo):
    sha = commit(repo, "v2\n")
    commit(repo, "v3\n")
    assert run(repo, "set", "demo", "T1", "verifying", "--commit", sha) == 0
    assert str(data(repo)["tasks"][0]["sha"]) == sha


def test_set_rejects_unknown_target_or_value(repo):
    assert run(repo, "set", "demo", "T9", "verifying") == 1
    assert run(repo, "set", "demo", "T1", "pass") == 1
    assert run(repo, "set", "demo", "AC1", "done") == 1
    assert run(repo, "set", "demo", "T1", "done") == 1      # done is reached by the checks, not set


def test_task_repo_records_and_validates_the_commit_in_that_repo(repo, tmp_path_factory):
    other = tmp_path_factory.mktemp("other")
    init_repo(other, {"f.txt": "v1\n"})
    other_sha = commit_in(other, "f.txt", "v2\n")
    commit(repo, "v2\n")
    assert run(repo, "set", "demo", "T1", "verifying") == 0
    text = feature(repo).read_text().replace(
        "    covers: [AC2]\n", "    covers: [AC2]\n    repo: %s\n" % other, 1)
    feature(repo).write_text(text)
    assert run(repo, "set", "demo", "T2", "verifying", "--commit", other_sha) == 0
    assert str(data(repo)["tasks"][1]["sha"]) == other_sha
    assert run(repo, "check", "demo") == 0


def give_t1_repo(root, repo_path):
    text = feature(root).read_text().replace(
        "    covers: [AC1]\n", "    covers: [AC1]\n    repo: %s\n" % repo_path, 1)
    feature(root).write_text(text)


@pytest.mark.skipif(os.name != "nt", reason="Git Bash paths exist only on Windows")
def test_task_repo_accepts_a_git_bash_path(real_repo, real_copy):
    other = real_copy()
    other_sha = real_commit(other, "f.txt", "v2\n", SUBJECTS["T1"])
    drive, rest = os.path.splitdrive(str(other))
    give_t1_repo(real_repo, "/%s%s" % (drive[0].lower(), rest.replace("\\", "/")))
    assert run(real_repo, "set", "demo", "T1", "verifying") == 0
    assert str(data(real_repo)["tasks"][0]["sha"]) == other_sha
    assert run(real_repo, "check", "demo") == 0


def test_task_repo_that_is_not_a_directory_is_named(repo, tmp_path, capsys):
    missing = (tmp_path / "no-such-repo").as_posix()
    give_t1_repo(repo, missing)
    capsys.readouterr()
    assert run(repo, "check", "demo") == 1
    assert "T1 repo %s is not a directory" % missing in capsys.readouterr().out
    assert run(repo, "set", "demo", "T1", "verifying") == 1
    assert "T1 repo %s is not a directory" % missing in capsys.readouterr().out


def commit_in(root, name, content, message="change"):
    """Commit a change to a tracked file in the fake; return the short sha."""
    (root / name).write_text(content)
    return INSTALLED["fake"].commit(root, message)


def real_commit(root, name, content, message):
    """Commit a change to a tracked file with real git; return the short sha."""
    (root / name).write_text(content)
    git(root, "commit", "-qam", message)
    return head(root)


# ---------------------------------------------------------------- set check

def build_all(root):
    commit(root, "a\n")
    assert run(root, "set", "demo", "T1", "verifying") == 0
    commit(root, "b\n", "T2")
    assert run(root, "set", "demo", "T2", "verifying") == 0


def test_set_check_pass_and_fail(repo):
    build_all(repo)
    assert run(repo, "set", "demo", "AC1", "pass") == 0
    assert run(repo, "set", "demo", "AC2", "fail") == 0
    d = data(repo)
    assert [c["status"] for c in d["checks"]] == ["pass", "fail"]
    assert [t["status"] for t in d["tasks"]] == ["done", "verifying"]
    assert run(repo, "check", "demo") == 0


def test_set_check_refuses_while_covering_task_is_open(repo):
    commit(repo, "a\n")
    assert run(repo, "set", "demo", "T1", "verifying") == 0
    assert run(repo, "set", "demo", "AC2", "pass") == 1         # T2 covers AC2 and is open
    assert run(repo, "set", "demo", "AC1", "pass") == 0


# ---------------------------------------------------------------- review and finish

def test_review_needs_every_task_verified(repo):
    commit(repo, "a\n")
    assert run(repo, "set", "demo", "T1", "verifying") == 0
    assert run(repo, "review", "demo") == 1       # T2 is still todo
    commit(repo, "b\n", "T2")
    assert run(repo, "set", "demo", "T2", "verifying") == 0
    assert run(repo, "review", "demo") == 0
    assert data(repo)["status"] == "review"


def test_finish_refuses_until_checks_pass_and_review_recorded(repo, capsys):
    build_all(repo)
    assert run(repo, "review", "demo") == 0
    assert run(repo, "set", "demo", "AC1", "pass") == 0
    assert run(repo, "finish", "demo") == 1
    assert "AC2" in capsys.readouterr().out
    assert run(repo, "set", "demo", "AC2", "pass") == 0
    assert run(repo, "finish", "demo") == 1
    assert "review.yaml" in capsys.readouterr().out
    review_file(repo).write_text("findings: []\n")
    assert run(repo, "finish", "demo") == 0
    assert data(repo)["status"] == "done"
    assert run(repo, "check", "demo") == 0


def test_finish_refuses_before_review(repo):
    build_all(repo)
    assert run(repo, "finish", "demo") == 1


# ---------------------------------------------------------------- roadmap

ROADMAP = """\
vision: |
  Make reports portable.
approved: 2026-11-10
milestones:
  - id: M1
    title: Export
    outcome: Users get reports out of the app.
    features:
      - id: F1.1
        title: CSV export
        goal: Export the report as CSV.
        done_when: The report downloads as CSV.
        blocked_by: []
      - id: F1.2
        title: Scheduled export
        goal: Email the CSV weekly.
        done_when: A weekly email carries the CSV.
        blocked_by: [F1.1]
  - id: M2
    title: Share
    outcome: Users share reports.
    features:
      - id: F2.1
        title: Share link
        goal: Share a read-only link.
        done_when: A link opens the report read-only.
        blocked_by: [M1]
"""


def write_roadmap(root, text=ROADMAP):
    (root / ".specs" / "roadmap.yaml").write_text(text)


def link_feature(root, rid, status="approved"):
    feature(root).write_text(FEATURE.replace("status: approved", "status: %s" % status)
                             + "roadmap: %s\n" % rid)


def test_roadmap_derives_status_and_frontier(repo, capsys):
    write_roadmap(repo)
    link_feature(repo, "F1.1", status="building")
    assert run(repo, "roadmap") == 0
    out = capsys.readouterr().out
    assert "building  F1.1" in out and "[demo]" in out
    assert "M1 - Export: 0/2 done" in out
    assert "Ready to start" not in out  # F1.2 waits on F1.1, F2.1 on all of M1


@pytest.mark.parametrize("value,code", [(None, 0), ('"additive: new files only"', 0), ('""', 1), ("true", 1)])
def test_roadmap_checks_mergeable_alone(repo, capsys, value, code):
    text = ROADMAP if value is None else ROADMAP.replace(
        "    title: Export\n", "    title: Export\n    mergeable_alone: %s\n" % value, 1)
    write_roadmap(repo, text)
    assert run(repo, "roadmap") == code
    error = "ERROR: M1 'mergeable_alone' must be a non-empty string"
    assert (error in capsys.readouterr().out) == bool(code)


def test_roadmap_step_and_template_ask_for_mergeable_alone():
    draft = flow_file("steps", "roadmap.md").split("4. ", 1)[1].split("\n5. ", 1)[0]
    assert "`mergeable_alone`" in draft and "every milestone but the last" in draft
    assert "additive, behind a flag, or no existing flow changed" in draft
    assert "joins the next milestone" in draft
    assert "    mergeable_alone: " in flow_file("templates", "roadmap.yaml")


def test_roadmap_frontier_opens_when_blocker_is_done(repo, capsys):
    write_roadmap(repo)
    link_feature(repo, "F1.1", status="done")
    assert run(repo, "roadmap") == 0
    out = capsys.readouterr().out
    assert "M1 - Export: 1/2 done" in out
    assert "Ready to start: F1.2 Scheduled export" in out
    assert "F2.1 Share link" not in out.split("Ready to start:")[1]


@pytest.mark.parametrize("old,new,expected", [
    ("blocked_by: [F1.1]", "blocked_by: [F9.9]", "unknown id F9.9"),
    ("        blocked_by: []\n      - id: F1.2", "        blocked_by: [F1.2]\n      - id: F1.2", "cycle"),
    ("      - id: F2.1", "      - id: F1.1", "id F1.1 is duplicated"),
    ("        done_when: A link opens the report read-only.\n", "", "F2.1 needs 'done_when'"),
    ("vision: |\n  Make reports portable.\n", "", "'vision' is required"),
])
def test_roadmap_rejects(repo, capsys, old, new, expected):
    assert ROADMAP.count(old) == 1, old
    write_roadmap(repo, ROADMAP.replace(old, new))
    assert run(repo, "roadmap") == 1
    assert expected in capsys.readouterr().out


def test_roadmap_rejects_two_features_on_one_entry(repo, capsys):
    write_roadmap(repo)
    link_feature(repo, "F1.1")
    other = repo / ".specs" / "features" / "other"
    other.mkdir()
    (other / "feature.yaml").write_text(feature(repo).read_text())
    assert run(repo, "roadmap") == 1
    assert "linked by several features" in capsys.readouterr().out


def test_feature_check_rejects_unknown_roadmap_link(repo, capsys):
    write_roadmap(repo)
    link_feature(repo, "F7.7")
    assert run(repo, "check", "demo") == 1
    assert "roadmap: F7.7 is not a feature" in capsys.readouterr().out
    link_feature(repo, "F1.1")
    assert run(repo, "check", "demo") == 0


def test_feature_check_rejects_link_without_roadmap(repo, capsys):
    link_feature(repo, "F1.1")
    assert run(repo, "check", "demo") == 1
    assert "does not exist" in capsys.readouterr().out


def test_status_lists_frontier(repo, capsys):
    assert run(repo, "status", "demo") == 0
    out = capsys.readouterr().out
    assert "ready    T1" in out
    assert "blocked  T2  Second (by T1)" in out


@pytest.fixture
def split(tmp_path, fake):
    """A git repo for the code and a specs folder outside it."""
    code = tmp_path / "code"
    code.mkdir()
    init_repo(code, {"code.txt": "v1\n"})
    specs = tmp_path / "task" / ".specs"
    write_feature(specs / "features" / "demo")
    return code, specs


def run_split(code, specs, *args):
    return flow.main(["--root", str(code), "--specs", str(specs)] + list(args))


def test_specs_outside_root_records_commit_from_root(split):
    code, specs = split
    sha = commit(code, "v2\n")
    assert run_split(code, specs, "set", "demo", "T1", "verifying") == 0
    d = yaml.safe_load((specs / "features" / "demo" / "feature.yaml").read_text())
    assert str(d["tasks"][0]["sha"]) == sha
    assert run_split(code, specs, "check", "demo") == 0


def test_specs_outside_root_still_refuses_uncommitted_code(split):
    code, specs = split
    (code / "code.txt").write_text("dirty\n")
    assert run_split(code, specs, "set", "demo", "T1", "verifying") == 1


def test_specs_outside_root_reads_its_roadmap(split, capsys):
    code, specs = split
    (specs / "roadmap.yaml").write_text(ROADMAP)
    feature_path = specs / "features" / "demo" / "feature.yaml"
    feature_path.write_text(FEATURE.replace("status: approved", "status: done") + "roadmap: F1.1\n")
    assert run_split(code, specs, "roadmap") == 0
    assert "done      F1.1" in capsys.readouterr().out


def test_untracked_specs_inside_root_do_not_block_done(real_copy):
    root = real_copy()
    specs = root / "notes" / "specs"
    write_feature(specs / "features" / "demo")
    real_commit(root, "code.txt", "v2\n", SUBJECTS["T1"])
    assert run_split(root, specs, "set", "demo", "T1", "verifying") == 0


@pytest.fixture
def home(real_copy):
    """A repo holding several task folders (tasks/mine, tasks/other), the first with its own .specs."""
    root = real_copy()
    specs = root / "tasks" / "mine" / ".specs"
    write_feature(specs / "features" / "demo")
    real_commit(root, "tasks/mine/notes.md", "v2\n", SUBJECTS["T1"])
    return root, specs


def test_dirty_files_of_other_tasks_do_not_block_verifying(home):
    root, specs = home
    (root / "tasks" / "other" / "notes.md").write_text("dirty\n")
    (root / "todo.md").write_text("dirty\n")
    (root / "tasks" / "other" / "new.md").write_text("untracked\n")
    assert run_split(root, specs, "set", "demo", "T1", "verifying") == 0


def test_dirty_files_of_its_own_task_folder_still_block_verifying(home):
    root, specs = home
    (root / "tasks" / "mine" / "notes.md").write_text("dirty\n")
    assert run_split(root, specs, "set", "demo", "T1", "verifying") == 1


# ---------------------------------------------------------------- new and roadmap --approve

def test_new_writes_a_draft_skeleton_and_the_spec(repo):
    assert run(repo, "new", "F1.1-csv", "--title", "CSV export", "--size", "M", "--repo", "ponto-api",
               "--decisions", "D-23,D-24", "--validations", "V-01", "--test", "npm test") == 0
    folder = repo / ".specs" / "features" / "F1.1-csv"
    d = yaml.safe_load((folder / "feature.yaml").read_text())
    assert (d["id"], d["title"], d["size"], d["status"], d["repo"], d["test"]) == \
        ("F1.1-csv", "CSV export", "M", "draft", "ponto-api", "npm test")
    assert d["story"] == {"decisions": ["D-23", "D-24"], "validations": ["V-01"]}
    assert d["approved"] == {"spec": None, "tasks": None} and d["base"] is None
    assert (folder / "spec.md").read_text().startswith("# CSV export\n")


def new_feature_text(repo):
    assert run(repo, "new", "F1.1-csv", "--title", "CSV export", "--size", "S") == 0
    return (repo / ".specs" / "features" / "F1.1-csv" / "feature.yaml").read_text()


def test_new_writes_a_commented_example(repo):
    text = new_feature_text(repo)
    d = yaml.safe_load(text)
    assert (d["acceptance"], d["tasks"], d["checks"]) == ([], [], [])
    for line in ("# acceptance:", "#   - id: AC1", "#     text: ",
                 "# tasks:", "#   - id: T1", "#     title: ", "#     covers: [AC1]", "#     blocked_by: []",
                 "#     verify: ", "#     commit: ", "#     status: todo",
                 "# checks:", "#   - ac: AC1", "#     manual: ", "#     status: pending"):
        assert "\n" + line in text, line


def test_new_example_uncommented_passes_check(repo, capsys):
    text = new_feature_text(repo)
    lines = [l for l in text.splitlines(True) if l not in ("acceptance: []\n", "tasks: []\n", "checks: []\n")]
    uncommented = "".join(l[2:] if re.match(r"^# (acceptance|tasks|checks):|^#   ", l) else l for l in lines)
    path = repo / ".specs" / "features" / "F1.1-csv" / "feature.yaml"
    path.write_text(uncommented)
    d = yaml.safe_load(uncommented)
    assert [len(d[k]) for k in ("acceptance", "tasks", "checks")] == [1, 1, 1]
    capsys.readouterr()
    assert run(repo, "check", "F1.1-csv") == 0, capsys.readouterr().out


def test_stage_reviews_feature_goes_from_new_to_done_without_tasks(repo, capsys):
    assert run(repo, "new", "F9-branch-review", "--title", "Branch reviews", "--size", "S", "--stage-reviews") == 0
    path = repo / ".specs" / "features" / "F9-branch-review" / "feature.yaml"
    d = yaml.safe_load(path.read_text())
    assert d["kind"] == "stage-reviews" and d["tasks"] == []
    assert [a["id"] for a in d["acceptance"]] == ["AC1"] and [c["ac"] for c in d["checks"]] == ["AC1"]
    assert run(repo, "approve", "F9-branch-review", "spec") == 0
    assert run(repo, "review", "F9-branch-review") == 0
    capsys.readouterr()
    assert run(repo, "finish", "F9-branch-review") == 1
    assert "needs review.yaml" in capsys.readouterr().out
    assert run(repo, "finding", "F9-branch-review", "--none", "--axes", "hygiene,independent") == 0
    assert run(repo, "set", "F9-branch-review", "AC1", "pass") == 0
    assert run(repo, "finish", "F9-branch-review") == 0
    assert yaml.safe_load(path.read_text())["status"] == "done"


def test_pr_feature_is_approved_reviewed_and_finished_with_no_tasks(repo, capsys):
    assert run(repo, "new", "final-pr", "--title", "Final PR", "--size", "S", "--pr-feature") == 0
    path = repo / ".specs" / "features" / "final-pr" / "feature.yaml"
    d = yaml.safe_load(path.read_text())
    assert d["kind"] == "pr" and d["tasks"] == []
    assert [a["id"] for a in d["acceptance"]] == ["AC1"] and [c["ac"] for c in d["checks"]] == ["AC1"]
    assert d["acceptance"][0]["text"].startswith("WHEN the independent review ran THEN")
    assert run(repo, "check", "final-pr") == 0
    assert run(repo, "approve", "final-pr", "spec") == 0
    assert run(repo, "review", "final-pr") == 0
    capsys.readouterr()
    assert run(repo, "finish", "final-pr") == 1
    assert "pr needs review.yaml" in capsys.readouterr().out
    assert run(repo, "finding", "final-pr", "--none", "--axes", "independent") == 0
    assert run(repo, "set", "final-pr", "AC1", "pass") == 0
    assert run(repo, "finish", "final-pr") == 0
    assert yaml.safe_load(path.read_text())["status"] == "done"


@pytest.mark.parametrize("extra,clash", [(["--stage-reviews"], "--stage-reviews"), (["--roadmap", "F1.1"], "--roadmap")])
def test_pr_feature_refuses_stage_reviews_and_roadmap(repo, capsys, extra, clash):
    assert run(repo, "new", "final-pr", "--title", "Final PR", "--size", "S", "--pr-feature", *extra) == 1
    out = capsys.readouterr().out
    assert out.count("\n") == 1 and "--pr-feature" in out and clash in out
    assert not (repo / ".specs" / "features" / "final-pr").exists()


def test_a_feature_with_no_tasks_is_still_refused_without_stage_reviews(repo, capsys):
    new_feature_text(repo)
    path = repo / ".specs" / "features" / "F1.1-csv" / "feature.yaml"
    path.write_text(path.read_text().replace("acceptance: []", "acceptance:\n  - {id: AC1, text: WHEN X THEN Y}"))
    capsys.readouterr()
    assert run(repo, "approve", "F1.1-csv", "spec") == 1
    assert "'tasks' is empty" in capsys.readouterr().out


def test_new_refuses_to_overwrite_a_feature(repo, capsys):
    assert run(repo, "new", "demo", "--title", "Again", "--size", "S") == 1
    assert "already exists" in capsys.readouterr().out
    assert data(repo)["title"] == "Demo feature"


def test_new_links_a_roadmap_feature_and_rejects_an_unknown_one(repo, capsys):
    write_roadmap(repo)
    assert run(repo, "new", "F1.1-csv", "--title", "CSV", "--size", "M", "--roadmap", "F1.1") == 0
    path = repo / ".specs" / "features" / "F1.1-csv" / "feature.yaml"
    assert yaml.safe_load(path.read_text())["roadmap"] == "F1.1"
    assert run(repo, "new", "F9.9-x", "--title", "X", "--size", "M", "--roadmap", "F9.9") == 1
    assert "F9.9 is not a feature" in capsys.readouterr().out
    assert not (repo / ".specs" / "features" / "F9.9-x").exists()


def test_roadmap_approve_stamps_today_and_keeps_the_rest(repo):
    write_roadmap(repo, ROADMAP.replace("approved: 2026-11-10\n", ""))
    assert run(repo, "roadmap", "--approve") == 0
    text = (repo / ".specs" / "roadmap.yaml").read_text()
    assert yaml.safe_load(text)["approved"] == datetime.date.today()
    unchanged = "".join(l for l in text.splitlines(True) if not l.lstrip().startswith("status:"))
    assert unchanged == ROADMAP.replace("approved: 2026-11-10", "approved: %s" % datetime.date.today().isoformat())


def test_roadmap_approve_refuses_an_invalid_roadmap(repo):
    broken = ROADMAP.replace("approved: 2026-11-10\n", "").replace("blocked_by: [F1.1]", "blocked_by: [F9.9]")
    write_roadmap(repo, broken)
    assert run(repo, "roadmap", "--approve") == 1
    assert (repo / ".specs" / "roadmap.yaml").read_text() == broken


# ---------------------------------------------------------------- finding

def findings(root):
    return review(root)["findings"] if review_file(root).exists() else None


def utf8_findings(root):
    """The findings read as UTF-8, the encoding flow writes, whatever the locale."""
    return yaml.safe_load(review_file(root).read_text(encoding="utf-8"))["findings"]


def test_finding_reads_back_non_ascii_and_multi_line_values(repo):
    hunk = "if x:\n    return 'não'\n"
    assert run(repo, "finding", "demo", "--text", "Ação: 12", "--source", "user", "--file", "src/x.py",
               "--line", "3", "--hunk", hunk, "--fix", "yes") == 0
    assert run(repo, "finding", "demo", "--text", "2026", "--source", "user",
               "--action", "wontfix", "--reason", "Fica assim:\nlinha dois") == 0
    assert utf8_findings(repo) == [
        {"id": "R-1", "text": "Ação: 12", "source": "user", "file": "src/x.py", "line": 3,
         "hunk": hunk, "fix": "yes"},
        {"id": "R-2", "text": "2026", "source": "user", "action": "wontfix", "reason": "Fica assim:\nlinha dois"}]
    raw = review_file(repo).read_text(encoding="utf-8")
    assert "\\u" not in raw
    assert "    file: src/x.py\n" in raw and '    text: "2026"\n' in raw  # lib's rule: bare when safe, else quoted
    assert run(repo, "finding", "demo", "R-2", "--action", "wontfix", "--reason", "Outra:\nrazão") == 0
    assert utf8_findings(repo)[1] == {"id": "R-2", "text": "2026", "source": "user", "action": "wontfix",
                                 "reason": "Outra:\nrazão"}
    assert run(repo, "finding", "demo", "R-2", "--action", "fix", "--task", "T1") == 0
    assert utf8_findings(repo)[1] == {"id": "R-2", "text": "2026", "source": "user", "action": "fix", "task": "T1"}
    assert run(repo, "check", "demo") == 0


def test_finding_creates_review_yaml_with_stamps(repo):
    assert run(repo, "finding", "demo", "--text", "AC2 test misses a quote", "--source", "spec-review") == 0
    doc = review(repo)
    assert str(doc["base"]) == "abc1234"
    assert str(doc["head"]) == head(repo)
    assert doc["created"] == datetime.date.today()
    assert doc["findings"] == [{"id": "R-1", "text": "AC2 test misses a quote", "source": "spec-review"}]
    assert run(repo, "check", "demo") == 0


def test_finding_appends_next_id_with_details(repo):
    assert run(repo, "finding", "demo", "--text", "a: b", "--source", "user") == 0
    assert run(repo, "finding", "demo", "--text", "Off by one", "--source", "correctness-review",
               "--severity", "should-fix", "--confidence", "high", "--file", "src/x.py", "--line", "12",
               "--hunk", "for i in range(n + 1):", "--fix", "Use range(n)") == 0
    assert run(repo, "finding", "demo", "--text", "Rename", "--source", "standards-review",
               "--action", "fix", "--task", "T2") == 0
    assert findings(repo) == [
        {"id": "R-1", "text": "a: b", "source": "user"},
        {"id": "R-2", "text": "Off by one", "source": "correctness-review", "severity": "should-fix",
         "confidence": "high", "file": "src/x.py", "line": 12, "hunk": "for i in range(n + 1):",
         "fix": "Use range(n)"},
        {"id": "R-3", "text": "Rename", "source": "standards-review", "action": "fix", "task": "T2"}]
    assert run(repo, "check", "demo") == 0


@pytest.mark.parametrize("extra", [
    ["--source", "user", "--action", "fix"],
    ["--source", "user", "--action", "fix", "--task", "T9"],
    ["--source", "user", "--action", "wontfix"],
    ["--source", "pr-comment"],
    ["--source", "user", "--comment-id", "7"],
    ["--source", "user", "--line", "0"],
    [],
])
def test_new_finding_rejects_bad_input_unchanged(repo, extra):
    assert run(repo, "finding", "demo", "--text", "first", "--source", "user") == 0
    before = review_file(repo).read_text()
    assert run(repo, "finding", "demo", "--text", "x", *extra) == 1
    assert review_file(repo).read_text() == before


@pytest.mark.parametrize("bad", [["--severity", "huge"], ["--confidence", "sure"], ["--source", "gossip"]])
def test_new_finding_rejects_unknown_choices(repo, bad):
    with pytest.raises(SystemExit):
        run(repo, "finding", "demo", "--text", "x", "--source", "user", *bad)
    assert findings(repo) is None


def test_finding_never_writes_feature_yaml(repo):
    before = feature(repo).read_text()
    assert run(repo, "finding", "demo", "--text", "x", "--source", "user") == 0
    assert run(repo, "finding", "demo", "--text", "y", "--source", "user", "--action", "wontfix", "--reason", "r") == 0
    assert feature(repo).read_text() == before


def test_finding_refuses_a_legacy_block(repo, capsys):
    feature(repo).write_text(FEATURE + "review:\n  findings: []\n")
    capsys.readouterr()
    assert run(repo, "finding", "demo", "--text", "x", "--source", "user") == 1
    assert "review.yaml" in capsys.readouterr().out
    assert not review_file(repo).exists()


def test_finding_sets_and_changes_the_outcome(repo, capsys):
    assert run(repo, "finding", "demo", "--text", "a", "--source", "spec-review", "--severity", "nit") == 0
    assert run(repo, "finding", "demo", "--text", "b", "--source", "user") == 0
    capsys.readouterr()
    assert run(repo, "finding", "demo", "R-1", "--action", "fix", "--task", "T2") == 0
    out = capsys.readouterr().out
    assert "R-1" in out and "no action -> fix T2" in out
    assert findings(repo)[0] == {"id": "R-1", "text": "a", "source": "spec-review", "severity": "nit",
                                 "action": "fix", "task": "T2"}
    assert run(repo, "finding", "demo", "R-1", "--action", "wontfix", "--reason", "too small") == 0
    assert "fix T2 -> wontfix" in capsys.readouterr().out
    assert findings(repo) == [
        {"id": "R-1", "text": "a", "source": "spec-review", "severity": "nit", "action": "wontfix", "reason": "too small"},
        {"id": "R-2", "text": "b", "source": "user"}]
    assert run(repo, "check", "demo") == 0


@pytest.mark.parametrize("args", [
    ["R-9", "--action", "wontfix", "--reason", "r"],
    ["R-1", "--action", "fix", "--task", "T9"],
    ["R-1", "--action", "fix"],
    ["R-1", "--action", "wontfix"],
    ["R-1"],
    ["R-1", "--action", "wontfix", "--reason", "r", "--text", "new text"],
    ["R-1", "--none"],
])
def test_finding_outcome_rejects_unknown_id_or_task(repo, args):
    assert run(repo, "finding", "demo", "--text", "a", "--source", "user") == 0
    before = review_file(repo).read_text()
    assert run(repo, "finding", "demo", *args) == 1
    assert review_file(repo).read_text() == before


def test_finding_outcome_needs_review_yaml(repo):
    assert run(repo, "finding", "demo", "R-1", "--action", "wontfix", "--reason", "r") == 1
    assert not review_file(repo).exists()


def test_finding_none_writes_a_clean_review_yaml(repo, capsys):
    assert run(repo, "finding", "demo", "--none", "--axes", "spec,standards") == 0
    assert findings(repo) == []
    assert yaml.safe_load(review_file(repo).read_text())["axes"] == ["spec", "standards"]
    capsys.readouterr()
    assert run(repo, "check", "demo") == 0
    assert "names no axes" not in capsys.readouterr().out


def test_finding_none_needs_axes(repo, capsys):
    capsys.readouterr()
    assert run(repo, "finding", "demo", "--none") == 1
    assert "--axes" in capsys.readouterr().out
    assert not review_file(repo).exists()


@pytest.mark.parametrize("axes,named", [
    ("spec,style", "style"),
    ("spec", "standards"),
    ("standards,tests", "spec"),
])
def test_finding_none_rejects_bad_axes(repo, capsys, axes, named):
    capsys.readouterr()
    assert run(repo, "finding", "demo", "--none", "--axes", axes) == 1
    assert named in capsys.readouterr().out
    assert not review_file(repo).exists()


def test_finding_none_of_a_size_s_feature_needs_one_axis(repo):
    feature(repo).write_text(FEATURE.replace("size: M", "size: S"))
    assert run(repo, "finding", "demo", "--none", "--axes", "standards") == 0
    assert yaml.safe_load(review_file(repo).read_text())["axes"] == ["standards"]


def test_axes_without_none_are_refused(repo, capsys):
    capsys.readouterr()
    assert run(repo, "finding", "demo", "--text", "x", "--source", "user", "--axes", "spec") == 1
    assert "--axes only goes with --none" in capsys.readouterr().out
    assert not review_file(repo).exists()


@pytest.mark.parametrize("axes", ["[spec, style]", "spec"])
def test_check_rejects_axes_that_are_not_known(repo, capsys, axes):
    review_file(repo).write_text("base: abc1234\naxes: %s\nfindings: []\n" % axes)
    code, out = check_output(repo, capsys)
    assert code == 1 and "axes must be a list of" in out


def test_a_finding_keeps_the_axes_of_a_clean_call(repo, capsys):
    assert run(repo, "finding", "demo", "--none", "--axes", "spec,standards") == 0
    assert run(repo, "finding", "demo", "--text", "x", "--source", "user") == 0
    doc = yaml.safe_load(review_file(repo).read_text())
    assert doc["axes"] == ["spec", "standards"]
    assert doc["findings"] == [{"id": "R-1", "text": "x", "source": "user"}]
    assert check_output(repo, capsys)[0] == 0


def test_finding_none_merges_with_recorded_axes(repo):
    assert run(repo, "finding", "demo", "--none", "--axes", "spec,standards") == 0
    assert run(repo, "finding", "demo", "--none", "--axes", "tests,spec,tests,security") == 0
    doc = yaml.safe_load(review_file(repo).read_text())
    assert doc["axes"] == ["spec", "standards", "tests", "security"]
    assert doc["findings"] == []


@pytest.mark.parametrize("axes,code", [("standards", 0), ("tests", 1)])
def test_finding_none_reads_the_size_rule_on_the_merged_axes(repo, capsys, axes, code):
    review_file(repo).write_text("base: abc1234\naxes: [spec]\nfindings: []\n")
    capsys.readouterr()
    assert run(repo, "finding", "demo", "--none", "--axes", axes) == code
    doc = yaml.safe_load(review_file(repo).read_text())
    if code:
        assert "size M needs a review on both spec and standards: standards did not run" in capsys.readouterr().out
        assert doc["axes"] == ["spec"]
    else:
        assert doc["axes"] == ["spec", "standards"]


def test_none_refuses_recorded_axes_not_a_list(repo, capsys):
    review_file(repo).write_text("base: abc1234\naxes: spec\nfindings: []\n")
    before = review_file(repo).read_text()
    capsys.readouterr()
    assert run(repo, "finding", "demo", "--none", "--axes", "standards") == 1
    assert "axes must be a list" in capsys.readouterr().out
    assert review_file(repo).read_text() == before


def test_none_refuses_unknown_recorded_axis(repo, capsys):
    review_file(repo).write_text("base: abc1234\naxes: [style]\nfindings: []\n")
    before = review_file(repo).read_text()
    capsys.readouterr()
    assert run(repo, "finding", "demo", "--none", "--axes", "spec,standards") == 1
    assert "style" in capsys.readouterr().out
    assert review_file(repo).read_text() == before


def test_check_warns_on_a_clean_review_without_axes(repo, capsys):
    review_file(repo).write_text("base: abc1234\nfindings: []\n")
    code, out = check_output(repo, capsys)
    assert code == 0 and "clean review names no axes" in out


def test_finding_none_adds_its_axes_beside_findings(repo, capsys):
    run(repo, "finding", "demo", "--text", "x", "--action", "wontfix", "--reason", "y", "--source", "user")
    assert run(repo, "finding", "demo", "--none", "--axes", "tests") == 0
    doc = yaml.safe_load(review_file(repo).read_text())
    assert doc["axes"] == ["tests"]
    assert doc["findings"] == [{"id": "R-1", "text": "x", "source": "user", "action": "wontfix", "reason": "y"}]
    assert run(repo, "finding", "demo", "--text", "z", "--source", "user") == 0
    doc = yaml.safe_load(review_file(repo).read_text())
    assert doc["axes"] == ["tests"] and [f["id"] for f in doc["findings"]] == ["R-1", "R-2"]
    assert check_output(repo, capsys)[0] == 0


def test_check_rejects_unknown_axes_beside_findings(repo, capsys):
    review_file(repo).write_text("base: abc1234\naxes: [style]\nfindings:\n  - id: R-1\n    text: x\n    source: user\n")
    code, out = check_output(repo, capsys)
    assert code == 1 and "axes must be a list of" in out


@pytest.mark.parametrize("extra", [["--action", "fix"], ["--action", "wontfix"]])
def test_finding_needs_its_task_or_reason(repo, extra):
    assert run(repo, "finding", "demo", "--text", "x", "--source", "user", *extra) == 1
    assert findings(repo) is None


def test_finding_appends_to_an_empty_list(repo):
    run(repo, "finding", "demo", "--none", "--axes", "spec,standards")
    assert run(repo, "finding", "demo", "--text", "x", "--action", "wontfix", "--reason", "y", "--source", "user") == 0
    assert len(findings(repo)) == 1


def wontfix(repo, *extra):
    return run(repo, "finding", "demo", "--text", "x", "--action", "wontfix", "--reason", "y", *extra)


def test_finding_records_the_pr_comment_and_its_id(repo):
    assert wontfix(repo, "--source", "pr-comment", "--comment-id", "2201") == 0
    assert findings(repo) == [{"id": "R-1", "text": "x", "source": "pr-comment", "comment_id": 2201,
                               "action": "wontfix", "reason": "y"}]


def test_finding_needs_a_known_source(repo):
    assert wontfix(repo) == 1
    with pytest.raises(SystemExit):
        wontfix(repo, "--source", "gossip")
    assert findings(repo) is None


@pytest.mark.parametrize("source", ["correctness-review", "tests-review", "security-review",
                                    "hygiene-review", "independent-review"])
def test_finding_accepts_each_review_source(repo, source):
    assert wontfix(repo, "--source", source) == 0
    assert findings(repo) == [{"id": "R-1", "text": "x", "source": source, "action": "wontfix", "reason": "y"}]


def test_finding_pr_comment_needs_its_id_and_only_it(repo):
    assert wontfix(repo, "--source", "pr-comment") == 1
    assert wontfix(repo, "--source", "user", "--comment-id", "7") == 1
    assert findings(repo) is None


def test_finding_ci_needs_no_comment_id(repo):
    assert wontfix(repo, "--source", "ci") == 0
    assert findings(repo) == [{"id": "R-1", "text": "x", "source": "ci", "action": "wontfix", "reason": "y"}]


def test_finding_ci_refuses_comment_id(repo, capsys):
    assert wontfix(repo, "--source", "ci", "--comment-id", "7") == 1
    assert "--comment-id only goes with --source pr-comment" in capsys.readouterr().out
    assert findings(repo) is None


def test_finding_refuses_a_comment_already_recorded(repo):
    assert wontfix(repo, "--source", "pr-comment", "--comment-id", "2201") == 0
    assert wontfix(repo, "--source", "pr-comment", "--comment-id", "2201") == 1
    assert len(findings(repo)) == 1


REVIEWED = FEATURE + "review:\n  findings:\n%s"


def test_check_warns_on_a_finding_without_source_and_accepts_it(repo, capsys):
    code, out = check_output(repo, capsys, REVIEWED % "    - text: a\n      action: wontfix\n      reason: r\n")
    assert code == 0 and "source" in out


@pytest.mark.parametrize("source", ["correctness-review", "tests-review", "security-review",
                                    "hygiene-review", "independent-review"])
def test_check_accepts_a_finding_with_a_new_source(repo, capsys, source):
    code, out = check_output(repo, capsys, REVIEWED % ("    - {text: a, action: wontfix, reason: r, source: %s}\n" % source))
    assert code == 0 and "source must be one of" not in out


def test_check_accepts_a_legacy_source_in_review_yaml(repo, capsys):
    review_file(repo).write_text("findings:\n  - {id: R-1, text: a, action: wontfix, reason: r, source: legacy}\n")
    code, out = check_output(repo, capsys)
    assert code == 0 and "source" not in out
    with pytest.raises(SystemExit):
        wontfix(repo, "--source", "legacy")
    assert len(findings(repo)) == 1


def test_source_help_names_bot_reviews(capsys):
    with pytest.raises(SystemExit):
        flow.main(["finding", "--help"])
    help_text = " ".join(capsys.readouterr().out.split())
    assert "a bot review (Copilot) is pr-comment" in help_text


def test_check_rejects_a_bad_source_and_a_pr_comment_without_id(repo, capsys):
    code, out = check_output(repo, capsys, REVIEWED % (
        "    - {text: a, action: wontfix, reason: r, source: gossip}\n"
        "    - {text: b, action: wontfix, reason: r, source: pr-comment}\n"))
    assert code == 1
    assert "source must be one of" in out
    assert "pr-comment without a 'comment_id'" in out


def test_check_rejects_the_same_comment_twice(repo, capsys):
    code, out = check_output(repo, capsys, REVIEWED % (
        "    - {text: a, action: wontfix, reason: r, source: pr-comment, comment_id: 5}\n"
        "    - {text: b, action: wontfix, reason: r, source: pr-comment, comment_id: 5}\n"))
    assert code == 1 and "comment_id 5 is recorded twice" in out


# ---------------------------------------------------------------- pr

def test_pr_records_the_url_and_replaces_it(repo):
    assert run(repo, "pr", "demo", "--url", "https://github.com/o/r/pull/1") == 0
    assert run(repo, "pr", "demo", "--url", "https://github.com/o/r/pull/2") == 0
    assert data(repo)["pr"] == "https://github.com/o/r/pull/2"
    assert "status: approved   # keep this comment" in feature(repo).read_text()


def test_pr_refuses_what_is_not_a_url(repo):
    assert run(repo, "pr", "demo", "--url", "pull 1") == 1
    assert "pr" not in data(repo)


def test_check_rejects_a_pr_that_is_not_a_url(repo, capsys):
    code, out = check_output(repo, capsys, FEATURE + "pr: pull 1\n")
    assert code == 1 and "'pr' must be a URL" in out


# ---------------------------------------------------------------- task state machine

def test_set_done_is_refused_and_explains(repo, capsys):
    commit(repo, "v2\n")
    capsys.readouterr()
    assert run(repo, "set", "demo", "T1", "done") == 1
    assert "AC<n> pass" in capsys.readouterr().out
    assert data(repo)["tasks"][0]["status"] == "todo"


def test_checks_passing_promote_the_task_to_done(repo):
    build_all(repo)
    assert run(repo, "set", "demo", "AC1", "pass") == 0
    assert [t["status"] for t in data(repo)["tasks"]] == ["done", "verifying"]
    assert "status: done" in feature(repo).read_text()
    assert run(repo, "set", "demo", "AC2", "pass") == 0
    assert [t["status"] for t in data(repo)["tasks"]] == ["done", "done"]
    assert run(repo, "check", "demo") == 0


def test_task_covering_two_criteria_waits_for_both(repo):
    feature(repo).write_text(FEATURE.replace("covers: [AC1]", "covers: [AC1, AC2]", 1)
                             .replace("covers: [AC2]", "covers: [AC2]"))
    commit(repo, "a\n")
    assert run(repo, "set", "demo", "T1", "verifying") == 0
    commit(repo, "b\n", "T2")
    assert run(repo, "set", "demo", "T2", "verifying") == 0
    assert run(repo, "set", "demo", "AC1", "pass") == 0
    assert data(repo)["tasks"][0]["status"] == "verifying"
    assert run(repo, "set", "demo", "AC2", "pass") == 0
    assert [t["status"] for t in data(repo)["tasks"]] == ["done", "done"]


def test_a_failing_check_sends_a_done_task_back_to_verifying(repo):
    build_all(repo)
    assert run(repo, "set", "demo", "AC1", "pass") == 0
    assert run(repo, "set", "demo", "AC1", "fail") == 0
    assert data(repo)["tasks"][0]["status"] == "verifying"
    assert run(repo, "check", "demo") == 0


def test_set_check_refuses_while_covering_task_is_only_started(repo):
    assert run(repo, "set", "demo", "T1", "doing") == 0
    assert run(repo, "set", "demo", "AC1", "pass") == 1


def test_a_verifying_task_cannot_go_back_to_doing(repo):
    commit(repo, "a\n")
    assert run(repo, "set", "demo", "T1", "verifying") == 0
    assert run(repo, "set", "demo", "T1", "doing") == 1


def test_verifying_releases_the_dependent_task(repo):
    commit(repo, "a\n")
    assert run(repo, "set", "demo", "T1", "verifying") == 0
    assert run(repo, "set", "demo", "T2", "doing") == 0


def test_check_rejects_verifying_without_sha_and_done_with_pending_check(repo, capsys):
    code, out = check_output(repo, capsys, FEATURE.replace("status: todo   # task comment", "status: verifying"))
    assert code == 1 and "T1 is verifying without a 'sha'" in out
    sha = commit(repo, "a\n")
    text = FEATURE.replace("status: todo   # task comment", "status: done\n    sha: %s" % sha)
    code, out = check_output(repo, capsys, text)
    assert code == 1 and "T1 is done but check AC1 is pending" in out


def test_check_rejects_a_started_task_whose_blocker_is_still_todo(repo, capsys):
    code, out = check_output(repo, capsys, FEATURE.replace("status: todo\n", "status: doing\n"))
    assert code == 1 and "T2 is doing but its blocker T1" in out


def test_status_does_not_list_a_verifying_task_as_ready(repo, capsys):
    commit(repo, "a\n")
    assert run(repo, "set", "demo", "T1", "verifying") == 0
    capsys.readouterr()
    assert run(repo, "status", "demo") == 0
    out = capsys.readouterr().out
    assert "verifying T1" in out and "ready    T2" in out and "ready    T1" not in out


# ---------------------------------------------------------------- roadmap status written

def test_roadmap_writes_the_status_of_features_and_milestones(repo):
    write_roadmap(repo)
    link_feature(repo, "F1.1", status="building")
    assert run(repo, "roadmap") == 0
    road = yaml.safe_load((repo / ".specs" / "roadmap.yaml").read_text())
    m1, m2 = road["milestones"]
    assert [f["status"] for f in m1["features"]] == ["building", "planned"]
    assert (m1["status"], m2["status"]) == ("building", "planned")
    assert "approved: 2026-11-10" in (repo / ".specs" / "roadmap.yaml").read_text()


def test_roadmap_status_follows_the_feature_commands(repo):
    write_roadmap(repo)
    link_feature(repo, "F1.1", status="approved")
    assert run(repo, "set", "demo", "T1", "doing") == 0
    road = yaml.safe_load((repo / ".specs" / "roadmap.yaml").read_text())
    assert road["milestones"][0]["features"][0]["status"] == "building"
    assert road["milestones"][0]["status"] == "building"


def test_roadmap_rewrites_a_status_edited_by_hand(repo):
    write_roadmap(repo)
    link_feature(repo, "F1.1", status="approved")
    assert run(repo, "roadmap") == 0
    path = repo / ".specs" / "roadmap.yaml"
    path.write_text(path.read_text().replace("status: approved", "status: done", 1))
    assert run(repo, "roadmap") == 0
    assert yaml.safe_load(path.read_text())["milestones"][0]["features"][0]["status"] == "approved"


def test_milestone_is_done_when_all_its_features_are(repo):
    write_roadmap(repo)
    link_feature(repo, "F1.1", status="done")
    assert run(repo, "roadmap") == 0
    road = yaml.safe_load((repo / ".specs" / "roadmap.yaml").read_text())
    assert road["milestones"][0]["status"] == "building"      # F1.2 still planned


# ---------------------------------------------------------------- review.yaml

def review_file(root):
    return root / ".specs" / "features" / "demo" / "review.yaml"


def review(root):
    return yaml.safe_load(review_file(root).read_text())


def finish_ready(root):
    build_all(root)
    assert run(root, "review", "demo") == 0
    assert run(root, "set", "demo", "AC1", "pass") == 0
    assert run(root, "set", "demo", "AC2", "pass") == 0


def test_finish_needs_review_yaml_with_every_outcome(repo, capsys):
    finish_ready(repo)
    capsys.readouterr()
    assert run(repo, "finish", "demo") == 1
    assert "needs review.yaml" in capsys.readouterr().out
    review_file(repo).write_text("findings:\n  - {id: R-1, text: a, source: user}\n"
                                 "  - {id: R-2, text: b, source: user, action: wontfix, reason: r}\n")
    assert run(repo, "finish", "demo") == 1
    out = capsys.readouterr().out
    assert "R-1 has no action" in out and "R-2" not in out
    review_file(repo).write_text("findings:\n  - {id: R-1, text: a, source: user, action: wontfix, reason: r}\n")
    assert run(repo, "finish", "demo") == 0
    assert data(repo)["status"] == "done"


def test_check_reports_review_yaml_errors(repo, capsys):
    review_file(repo).write_text(
        "findings:\n"
        "  - {id: R-1, text: a, source: gossip}\n"
        "  - {id: R-1, text: b, source: user, severity: huge, confidence: sure}\n"
        "  - {id: X9, text: c, source: user, action: fix, task: T9}\n"
        "  - {id: R-4, text: d, source: user, action: wontfix}\n"
        "  - {id: R-5, text: e, source: pr-comment}\n"
        "  - {id: R-6, text: f, source: pr-comment, comment_id: 7}\n"
        "  - {id: R-7, text: g, source: pr-comment, comment_id: 7}\n"
        "  - {id: R-8, text: h, source: user, action: maybe}\n")
    code, out = check_output(repo, capsys)
    assert code == 1
    for expected in ["R-1 source must be one of", "id R-1 is duplicated", "severity must be one of",
                     "confidence must be one of", "id X9 must be R-<n>", "fix without an existing 'task'",
                     "R-4 is a wontfix without a 'reason'", "R-5 is a pr-comment without a 'comment_id'",
                     "comment_id 7 is recorded twice", "R-8 action must be one of"]:
        assert expected in out, (expected, out)


@pytest.mark.parametrize("body", ["findings: oops\n", "base: abc1234\n"])
def test_check_rejects_review_yaml_without_a_findings_list(repo, capsys, body):
    review_file(repo).write_text(body)
    code, out = check_output(repo, capsys)
    assert code == 1 and "findings must be a list" in out
    capsys.readouterr()
    assert run(repo, "finding", "demo", "--none", "--axes", "spec,standards") == 1
    assert run(repo, "finding", "demo", "--text", "x", "--source", "user") == 1
    assert review_file(repo).read_text() == body


def test_check_reports_the_id_of_a_finding_without_text(repo, capsys):
    review_file(repo).write_text("findings:\n  - {id: R-1, text: a, source: user}\n  - {id: R-1, source: user}\n")
    code, out = check_output(repo, capsys)
    assert code == 1 and "id R-1 is duplicated" in out and "needs 'text'" in out


def test_check_accepts_a_review_yaml_with_open_findings(repo, capsys):
    review_file(repo).write_text("base: abc1234\nhead: abc1234\ncreated: 2026-11-17\nfindings:\n"
                                 "  - {id: R-1, text: a, source: spec-review, severity: nit, confidence: low}\n")
    code, out = check_output(repo, capsys)
    assert code == 0, out


def test_legacy_review_block_is_read_with_a_warning(repo, capsys):
    legacy = FEATURE + "review:\n  findings:\n    - {text: a, action: wontfix, reason: r, source: user}\n"
    code, out = check_output(repo, capsys, legacy)
    assert code == 0 and "legacy" in out
    assert run(repo, "status", "demo") == 0
    out = capsys.readouterr().out
    assert "Review findings: 1" in out and "legacy" in out
    review_file(repo).write_text("findings: []\n")
    code, out = check_output(repo, capsys)
    assert code == 1 and "both" in out


def test_finish_reads_a_legacy_review_block(repo):
    finish_ready(repo)
    feature(repo).write_text(feature(repo).read_text() + "review:\n  findings: []\n")
    assert run(repo, "finish", "demo") == 0


@pytest.mark.parametrize("old,new,expected", [
    ("blocked_by: [T1]", "blocked_by: T1", "ERROR: feature.yaml: T2 blocked_by must be a list ([T1])"),
    ("covers: [AC2]", "covers: AC2", "ERROR: feature.yaml: T2 covers must be a list ([AC2])"),
    ("checks:\n  - ac: AC1\n    test: \"test_demo.py > first\"\n    status: pending\n"
     "  - ac: AC2\n    manual: \"Click the button and read the message\"\n    status: pending\n",
     "checks: none\n", "ERROR: feature.yaml: checks must be a list ([none])"),
])
def test_check_fails_on_a_single_value_list_field(repo, capsys, old, new, expected):
    assert FEATURE.count(old) == 1, old
    code, out = check_output(repo, capsys, FEATURE.replace(old, new))
    assert code == 1
    assert expected in out, out


def test_roadmap_fails_on_a_single_value_blocked_by(repo, capsys):
    write_roadmap(repo, ROADMAP.replace("blocked_by: [F1.1]", "blocked_by: F1.1"))
    assert run(repo, "roadmap") == 1
    assert "ERROR: roadmap.yaml: F1.2 blocked_by must be a list ([F1.1])" in capsys.readouterr().out


def test_check_passes_a_null_list_field(repo):
    feature(repo).write_text(FEATURE.replace("blocked_by: []", "blocked_by:"))
    assert run(repo, "check", "demo") == 0


SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def router_text():
    return open(os.path.join(SKILL_DIR, "SKILL.md"), encoding="utf-8").read()


def router_section(heading):
    """The lines of SKILL.md under `## <heading>`, up to the next `## ` heading."""
    return router_text().split("\n## %s\n" % heading, 1)[1].split("\n## ", 1)[0]


def test_router_names_a_file_for_every_step():
    rows = dict(re.findall(r"^\| `(\w+)` \| `(steps/[\w.-]+)` \|", router_section("Steps"), re.M))
    steps = {"roadmap", "spec", "build", "close"}
    assert steps <= set(rows), "steps with no row in the router: %s" % sorted(steps - set(rows))
    missing = sorted(f for f in set(rows.values()) if not os.path.isfile(os.path.join(SKILL_DIR, f)))
    assert not missing, "the router names files that do not exist: %s" % missing


def test_router_names_every_finding_source():
    from review import SOURCES
    doc = open(os.path.join(SKILL_DIR, "docs", "review-yaml.md"), encoding="utf-8").read()
    listed = re.search(r"source: spec-review\s+# (.*)", doc).group(1)
    for source in SOURCES:
        assert "`%s`" % source in router_text(), "the router names no source %s" % source
        assert re.search(r"(^|\| )%s( \(|$| \|)" % re.escape(source), listed), "docs/review-yaml.md leaves out %s" % source


def test_router_names_every_command_and_option():
    table = router_text().split("| When | Command |", 1)[1].split("\n\n", 1)[0]
    rows = [[s.replace("\\|", "|") for s in re.findall(r"`([^`]*)`", line)] for line in table.splitlines()]
    sub = next(a for a in flow.build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    for command, parser in sub.choices.items():
        named = [span for spans in rows if any(re.match(r"%s(\s|$)" % command, s) for s in spans) for span in spans]
        assert named, "the router's command table names no `%s`" % command
        options = {o for a in parser._actions for o in a.option_strings if o not in ("-h", "--help")}
        absent = sorted(o for o in options if not any(o in s for s in named))
        assert not absent, "the router's `%s` leaves out %s" % (command, absent)


CATEGORY = re.compile(r"judge category `([\w-]+)`")


def flow_file(*parts):
    return open(os.path.join(SKILL_DIR, *parts), encoding="utf-8").read()


def rubric_categories():
    rubric = flow_file("..", "task", "judge", "rubric.md")
    return re.findall(r"^### `([\w-]+)`$", rubric.split("\n## Rules\n", 1)[1], re.M)


def test_approvals_who_answers_routes_by_category():
    section = flow_file("reference", "approvals.md").split("\n## Who answers\n", 1)[1].split("\n## ", 1)[0]
    for needed in ("autonomy.yaml", "judge/call.md", "task.py <task> judge --stop", "go on: auto",
                   "ask the user: shadow", "task.py <task> answer JV-nnn --agree", "--disagree --why",
                   "flow.py approve <feature> spec --by judge", "task.py <task> journal", "as proposals",
                   "`/flow` used alone"):
        assert needed in section, "Who answers does not say %r" % needed
    assert "--answer-file <file>" in section and '--answer "<reply>"' not in section
    assert section.index("model") < section.index("Spawn the judge") < section.index("task.py <task> judge")


def test_flow_stops_name_a_rubric_category():
    named = {step: CATEGORY.findall(flow_file("steps", step)) for step in ("spec.md", "build.md", "close.md")}
    assert set(named["spec.md"]) == {"spec"}
    assert set(named["build.md"]) == {"build-ask"}
    assert set(named["close.md"]) == {"findings", "manual-checks"}
    categories = rubric_categories()
    assert len(categories) == 7
    stray = {c for found in named.values() for c in found} - set(categories)
    assert not stray, "flow's steps name categories the rubric lacks: %s" % stray


def test_close_leaves_independent_to_the_task():
    close = flow_file("steps", "close.md")
    stage = close.split("**Stage reviews.**", 1)[1].split("\n4. ", 1)[0]
    rule = next(line for line in stage.splitlines() if "Inside a `/task` task" in line)
    assert "no `independent` call" in rule and "the task's pr step" in rule
    rows = [line for line in stage.splitlines() if line.lstrip().startswith("| ") and "--reviews independent" in line]
    assert len(rows) == 3 and all("used alone" in row for row in rows)
    assert "`task` review gives" not in close


def test_close_ends_a_task_session_with_the_next_command():
    end = flow_file("steps", "close.md").split("**Inside a `/task` task**", 1)[1].split("\n", 1)[0]
    assert "once `finish` exits 0 and the task folder is journalled" in end
    assert "`status.py <task> --next`" in end and "open a new session" in end
    assert "start no next feature" in end
