"""Tests for the targets status.py and task.py resolve. Run: python -m pytest <skill-dir>/scripts -q"""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import status  # noqa: E402
import task as task_cli  # noqa: E402
from conftest import FILES  # noqa: E402

NAME = "2026-11-20-1000-x"


def make_task(home, repo, name):
    root = home / "tasks" / repo / name
    for rel, text in FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    return root


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    make_task(home, "app", NAME)
    cfg = tmp_path / "config.yaml"
    cfg.write_text("home: %s\n" % home.as_posix(), encoding="utf-8")
    monkeypatch.setattr(status.task_target, "CONFIG", str(cfg))
    return home


def report(capsys, *argv):
    capsys.readouterr()
    code = status.main(list(argv))
    return code, capsys.readouterr().out.splitlines()


def folder_of(home):
    return home / "tasks" / "app" / NAME


def test_task_folder_prints_no_task_line(home, capsys, monkeypatch):
    folder = folder_of(home)
    monkeypatch.chdir(folder.parent)
    for target in (str(folder), folder.as_posix(), NAME):
        code, out = report(capsys, target)
        assert code != 2 and out[0].startswith("Step: "), target
        assert not out[1].startswith(("Task:", "Focus:")), target


@pytest.mark.parametrize("rel, focus", [
    (".specs/features/F1.1-a/spec.md", "feature F1.1-a"),
    (".specs/features/F1.1-a", "feature F1.1-a"),
    (".specs/roadmap.yaml", "roadmap"),
    ("decisions/D-01-source.yaml", "decision D-01"),
    ("validations/V-01-seen.yaml", "validation V-01"),
    ("pending.yaml", "pending"),
    ("follow-ups.yaml", "follow-ups"),
    ("context/now.md", "file context/now.md"),
])
def test_path_inside_task_sets_focus(home, capsys, rel, focus):
    code, out = report(capsys, str(folder_of(home) / rel))
    assert code != 2 and out[0].startswith("Step: ")
    assert out[1:3] == ["Task: tasks/app/%s" % NAME, "Focus: %s" % focus]


def test_at_mention_resolves_from_home(home, capsys, monkeypatch):
    monkeypatch.chdir(home.parent)
    code, out = report(capsys, "@tasks/app/%s/pending.yaml" % NAME)
    assert code != 2 and out[1:3] == ["Task: tasks/app/%s" % NAME, "Focus: pending"]


def test_no_target_walks_up_from_cwd(home, capsys, monkeypatch):
    inside = folder_of(home) / "repos" / "app" / "src"
    inside.mkdir(parents=True)
    monkeypatch.chdir(inside)
    code, out = report(capsys)
    assert code != 2 and out[1:3] == ["Task: tasks/app/%s" % NAME, "Focus: repo app"]
    monkeypatch.chdir(home / "tasks")
    assert report(capsys) == (2, ["Target: not a task - folder tasks"])


def test_file_outside_tasks_is_not_a_task(home, capsys):
    findings = home / "research" / "2026-12-02-study" / "findings.md"
    findings.parent.mkdir(parents=True)
    findings.write_text("# Findings\n", encoding="utf-8")
    assert report(capsys, str(findings)) == (2, ["Target: not a task - file research/2026-12-02-study/findings.md"])


def test_folder_outside_tasks_is_not_a_task(home, capsys, monkeypatch):
    tool = home / "tools" / "explainroo"
    tool.mkdir(parents=True)
    assert report(capsys, str(tool)) == (2, ["Target: not a task - folder tools/explainroo"])
    monkeypatch.chdir(tool)
    assert report(capsys) == (2, ["Target: not a task - folder tools/explainroo"])


def test_not_a_task_path_from_home_or_absolute(home, capsys, monkeypatch):
    outside = home.parent / "elsewhere" / "notes.txt"
    outside.parent.mkdir()
    outside.write_text("x\n", encoding="utf-8")
    assert report(capsys, str(outside)) == (2, ["Target: not a task - file %s" % outside.as_posix()])
    monkeypatch.chdir(home)
    assert report(capsys, "tasks" + os.sep + "app") == (2, ["Target: not a task - folder tasks/app"])


def test_missing_path_is_not_a_task(home, capsys, monkeypatch):
    monkeypatch.chdir(home)
    assert report(capsys, "research\\gone\\findings.md") == (2, ["Target: not a task - path research/gone/findings.md"])


def test_unknown_slug_is_not_a_task(home, capsys, monkeypatch):
    monkeypatch.chdir(home.parent)
    assert report(capsys, "unrelated-words") == (2, ["Target: not a task - slug unrelated-words"])


def test_task_py_resolves_and_refuses(home, capsys):
    journal = folder_of(home) / "journal.yaml"
    before = journal.read_text(encoding="utf-8")
    target = str(folder_of(home) / "decisions" / "D-01-source.yaml")
    assert task_cli.main([target, "journal", "--type", "note", "--text", "from a file"]) == 0
    assert "from a file" in journal.read_text(encoding="utf-8")
    written = journal.read_text(encoding="utf-8")
    capsys.readouterr()
    assert task_cli.main([str(home / "tasks"), "journal", "--type", "note", "--text", "lost"]) == 2
    assert capsys.readouterr().out.splitlines() == ["Target: not a task - folder tasks"]
    assert journal.read_text(encoding="utf-8") == written != before


def test_slug_resolves_with_task_line(home, capsys, monkeypatch):
    monkeypatch.chdir(home.parent)
    make_task(home, "app", "2026-11-25-1000-big-x")
    for slug in ("x", "X"):
        code, out = report(capsys, slug)
        assert code != 2 and out[0].startswith("Step: "), slug
        assert out[1] == "Task: tasks/app/%s" % NAME and not out[2].startswith("Focus:"), slug


def test_aha_url_resolves_as_slug(home, capsys, monkeypatch):
    monkeypatch.chdir(home.parent)
    make_task(home, "fr", "2026-11-21-0900-abc-74-1")
    for url in ("https://example.aha.io/develop/requirements/ABC-74-1",
                "https://example.aha.io/requirements/ABC-74-1?tab=comments"):
        code, out = report(capsys, url)
        assert code != 2 and out[1] == "Task: tasks/fr/2026-11-21-0900-abc-74-1", url


def test_aha_url_without_task_is_a_record(home, capsys, monkeypatch):
    monkeypatch.chdir(home.parent)
    make_task(home, "fr", "2026-11-21-0900-abc-74-1")
    for url, record in (("https://example.aha.io/develop/requirements/ABC-74-2", "ABC-74-2"),
                        ("https://example.aha.io/requirements/abd-74-1?tab=comments", "ABD-74-1")):
        assert report(capsys, url) == (2, ["Target: not a task - Aha record " + record])


def test_aha_slug_near_miss_needs_same_numbers(home, capsys, monkeypatch):
    monkeypatch.chdir(home.parent)
    make_task(home, "fr", "2026-11-21-0900-ahsmt-85-8")
    make_task(home, "fr", "2026-11-21-1000-ahsmt-47-2")
    assert report(capsys, "ahsmt-85-9") == (2, ["Target: not a task - Aha record AHSMT-85-9"])
    assert report(capsys, "AHSMT-47-3") == (2, ["Target: not a task - Aha record AHSMT-47-3"])


def test_closed_slug_says_where(home, capsys, monkeypatch):
    monkeypatch.chdir(home.parent)
    closed = home / "tasks" / "app" / "closed" / "2026-11-22-1000-gone"
    closed.mkdir(parents=True)
    (closed / "closed.md").write_text("# gone\n", encoding="utf-8")
    shown = "tasks/app/closed/2026-11-22-1000-gone"
    assert report(capsys, "gone") == (2, ["Closed: %s - restore with close.py %s restore" % (shown, shown)])


def test_ambiguous_slug_lists_folders(home, capsys, monkeypatch):
    monkeypatch.chdir(home.parent)
    make_task(home, "other", "2026-11-25-1000-x")
    make_task(home, "other", "2026-11-26-1000-big-x")
    assert report(capsys, "x") == (2, ["ERROR: x names 2 tasks:", "- tasks/app/%s" % NAME,
                                       "- tasks/other/2026-11-25-1000-x"])


@pytest.mark.parametrize("typed, said", [
    ("task-flow-scirpt", "Did you mean task-flow-script?"),
    ("task-flow-skill", "Did you mean task-flow-script?"),
    ("free-text", "Did you mean free-text-route?"),
    ("ahgsmt-47-2", "Did you mean ahsmt-47-2?"),
])
def test_near_miss_slug_suggests(home, capsys, monkeypatch, typed, said):
    monkeypatch.chdir(home.parent)
    for name in ("2026-12-01-1000-task-flow-script", "2026-12-03-1006-free-text-route",
                 "2026-12-02-1000-ahsmt-47-3", "2026-12-02-1100-ahsmt-47-2"):
        make_task(home, "skills", name)
    assert report(capsys, typed) == (2, [said])


def test_json_carries_target(home, capsys):
    folder = folder_of(home)
    _, out = report(capsys, str(folder / "decisions" / "D-01-source.yaml"), "--json")
    assert json.loads("\n".join(out))["target"] == {"folder": str(folder), "focus": {"kind": "decision", "id": "D-01"}}
    _, out = report(capsys, str(folder), "--json")
    assert json.loads("\n".join(out))["target"] == {"folder": str(folder), "focus": None}
