"""Tests for task.py --commit, on a real home repository: git's own pathspec behaviour is the criterion."""
import os
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import task as task_cli  # noqa: E402
from test_status import ACS, D01, V01, write  # noqa: E402

TASK = ("tasks", "app", "2026-11-20-1000-export-csv")
FILES = {"acs.yaml": ACS, "decisions/D-01-source.yaml": D01, "validations/V-01-published.yaml": V01,
         "journal.yaml": "[]\n", "pending.yaml": "[]\n"}


def git(home, *args):
    return subprocess.run(["git", "-C", str(home)] + list(args), check=True, capture_output=True,
                          stdin=subprocess.DEVNULL, text=True).stdout.strip()


@pytest.fixture(scope="session")
def home_template(tmp_path_factory):
    """A real home whose task folder is synced and committed, so it starts clean."""
    home = tmp_path_factory.mktemp("commit") / "home"
    root = home.joinpath(*TASK)
    for rel, text in FILES.items():
        write(root, rel, text)
    git(home, "init", "-q")
    with open(home / ".git" / "config", "a", encoding="utf-8") as f:
        f.write("[user]\n\tname = Test\n\temail = test@example.invalid\n")
    assert task_cli.main([str(root), "sync"]) == 0
    git(home, "add", "-A")
    git(home, "commit", "-q", "-m", "init")
    return home


@pytest.fixture
def root(tmp_path, home_template):
    shutil.copytree(home_template, tmp_path / "home")
    return tmp_path.joinpath("home", *TASK)


def home_of(root):
    return root.parents[2]


def run(root, *args):
    return task_cli.main([str(root)] + list(args))


def head(root, fmt="%s"):
    return git(home_of(root), "log", "-1", "--format=" + fmt)


def test_commit_holds_the_task_folder_with_a_generated_title(root):
    assert run(root, "new", "pending", "--with", "me", "--action", "Ask", "--note", "Asked", "--commit") == 0
    assert head(root) == "docs(export-csv): new pending P-1 J-001"
    changed = git(home_of(root), "show", "--name-only", "--format=", "HEAD").splitlines()
    assert sorted(changed) == ["/".join(TASK + (f,)) for f in ("journal.yaml", "pending.yaml")]
    assert git(home_of(root), "status", "--porcelain") == ""


def test_commit_title_names_the_follow_up(root):
    assert run(root, "new", "follow-up", "--text", "Split the archive", "--commit") == 0
    assert head(root) == "docs(export-csv): new follow-up FU-1"
    assert run(root, "close", "FU-1", "--commit") == 0
    assert head(root) == "docs(export-csv): close FU-1"


def test_journal_commit_is_titled_by_its_text(root):
    assert run(root, "journal", "--type", "note", "--text", "Read the exporter's code", "--commit") == 0
    assert head(root) == "docs(export-csv): Read the exporter's code"


def test_commit_takes_the_message(root):
    assert run(root, "journal", "--type", "note", "--text", "x", "--commit", "--message", "docs(x): read it") == 0
    assert head(root) == "docs(x): read it"


@pytest.mark.parametrize("args", [
    pytest.param(("decide", "D-01", "--decision", "Y", "--why", "Z"), id="refused"),
    pytest.param(("new", "decision", "orphan", "--title", "T", "--question", "Q"), id="orphan-fails"),
])
def test_a_refusal_or_a_failure_commits_nothing(root, args):
    before = head(root, "%H")
    assert run(root, *args, "--commit") == 1
    assert head(root, "%H") == before


def test_commit_leaves_other_staged_paths_staged(root):
    home = home_of(root)
    (home / "other.txt").write_text("x\n", encoding="utf-8")
    git(home, "add", "other.txt")
    assert run(root, "journal", "--type", "note", "--text", "x", "--commit") == 0
    assert "other.txt" not in git(home, "show", "--name-only", "--format=", "HEAD")
    assert git(home, "diff", "--cached", "--name-only") == "other.txt"


def test_a_failed_commit_says_what_was_saved_and_how_to_finish(root, tmp_path, capsys):
    loose = tmp_path / "loose" / root.name
    shutil.copytree(root, loose)
    assert run(loose, "new", "pending", "--with", "me", "--action", "Ask", "--commit") == 1
    out = capsys.readouterr().out
    assert "P-1 pending" in out
    assert "git add exited 128" in out
    assert "The changes are saved, only the commit is missing" in out
    assert "task.py %s sync --commit" % loose in out


def test_nothing_to_commit_is_not_an_error(root, capsys):
    before = head(root, "%H")
    assert run(root, "sync", "--commit") == 0
    assert "nothing to commit" in capsys.readouterr().out
    assert head(root, "%H") == before
