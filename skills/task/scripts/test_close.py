"""Tests for close.py, through its CLI. Run: python -m pytest <skill-dir>/scripts -q"""
import datetime
import hashlib
import os
import shutil
import subprocess
import sys
import zipfile

import pytest
import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import close as close_cli  # noqa: E402
import conftest  # noqa: E402
from conftest import FILES  # noqa: E402
from test_status import D02, V01, write  # noqa: E402
from test_task import PR, merge_folder, origin, repo_entry, run as task_run  # noqa: E402
from lib import fakegh, fakegit  # noqa: E402  (on sys.path through close.py)

PASSED = V01.replace("status: pending", "status: passed\ndate: 2026-11-20\nevidence: seen in vCenter")
OPEN_PENDING = "- id: P-1\n  with: [team]\n  action: Ask about the follow-up\n  status: open\n"


def closable(tmp_path, monkeypatch, pr_state="MERGED", local_merged=True):
    """A finished task: README repos with merged and no worktree, D-01 decided, V-01 passed, statuses synced,
    no open pending item. skills merged through PR 1 (answering `pr_state`), app locally through a task commit
    whose branch is gone (in main when `local_merged`)."""
    git, gh = fakegit.install(monkeypatch), fakegh.install(monkeypatch)
    sha = origin(git, tmp_path / "o-app", merged_into=["main"] if local_merged else [], delete=True)
    gh.pr(PR % 1, pr_state)
    root = merge_folder(tmp_path, [
        repo_entry("skills", tmp_path / "o-skills", main="true", worktree="null", merged="2026-11-20"),
        repo_entry("app", tmp_path / "o-app", worktree="null", merged="2026-11-20")],
        {"F1.1-a": ("skills", PR % 1, []), "F1.2-b": ("app", None, [sha])})
    write(root, "validations/V-01-published.yaml", PASSED)
    assert task_run(root, "sync") == 0
    return root, sha


def check(root):
    return close_cli.main([str(root), "check"])


def open_lines(out):
    return [line for line in out.splitlines() if line.startswith("OPEN: ")]


def test_check_clean_task(tmp_path, monkeypatch, capsys):
    root, _ = closable(tmp_path, monkeypatch)
    capsys.readouterr()
    assert check(root) == 0
    assert capsys.readouterr().out == "close check: nothing open\n"


def test_check_passes_with_an_open_follow_up(tmp_path, monkeypatch, capsys):
    root, _ = closable(tmp_path, monkeypatch)
    assert task_run(root, "new", "follow-up", "--text", "Split the archive", "--refs", "D-01,AC-1.1") == 0
    capsys.readouterr()
    assert check(root) == 0
    assert capsys.readouterr().out == "close check: nothing open\n"


@pytest.mark.parametrize("abandoned", [False, True])
def test_check_holds_on_an_open_pending_item(tmp_path, monkeypatch, capsys, abandoned):
    root, _ = closable(tmp_path, monkeypatch)
    for action in ("Ask", "Done already", "Ask again"):
        assert task_run(root, "new", "pending", "--with", "team", "--action", action) == 0
    assert task_run(root, "close", "P-2") == 0
    if abandoned:
        assert task_run(root, "abandon", "--why", "Costs more than it saves.") == 0
    capsys.readouterr()
    assert check(root) == 1
    assert open_lines(capsys.readouterr().out) == ["OPEN: P-1 is open", "OPEN: P-3 is open"]
    assert task_run(root, "defer", "P-1") == 0 and task_run(root, "close", "P-3") == 0
    assert check(root) == 0


def test_check_rechecks_merge_live(tmp_path, monkeypatch, capsys):
    root, sha = closable(tmp_path, monkeypatch, pr_state="OPEN", local_merged=False)
    capsys.readouterr()
    assert check(root) == 1
    assert open_lines(capsys.readouterr().out) == [
        "OPEN: F1.1-a: PR %s is OPEN" % (PR % 1),
        "OPEN: app: feat/x is gone and %s is not in main" % sha]


def test_check_names_a_clone_that_is_gone(tmp_path, monkeypatch, capsys):
    root, _ = closable(tmp_path, monkeypatch)
    shutil.rmtree(tmp_path / "o-app")
    capsys.readouterr()
    assert check(root) == 1
    assert open_lines(capsys.readouterr().out) == [
        "OPEN: app: clone %s is gone, so its merge cannot be checked; "
        "clone it again, or abandon the task if the project ended" % (tmp_path / "o-app").as_posix()]


def test_check_open_decision(tmp_path, monkeypatch, capsys):
    root, _ = closable(tmp_path, monkeypatch)
    for state in ("open", "proposed"):
        write(root, "decisions/D-02-name.yaml", D02.replace("status: open", "status: %s" % state))
        capsys.readouterr()
        assert check(root) == 1
        assert "OPEN: D-02 is %s" % state in open_lines(capsys.readouterr().out)


def test_check_pending_validation_with_pr_note(tmp_path, monkeypatch, capsys):
    root, _ = closable(tmp_path, monkeypatch)
    write(root, "validations/V-01-published.yaml", V01)
    acs = (root / "acs.yaml").read_text(encoding="utf-8")
    assert acs.count("- id: AC-1\n") == 1
    write(root, "acs.yaml", acs.replace("- id: AC-1\n", "- id: AC-1\n  pr_note: runs after the deploy\n"))
    assert task_run(root, "sync") == 0  # the folder itself is consistent: only V-01 is open
    capsys.readouterr()
    assert check(root) == 1
    assert open_lines(capsys.readouterr().out) == ["OPEN: V-01 is pending"]


def test_check_worktree_remains(tmp_path, monkeypatch, capsys):
    root, _ = closable(tmp_path, monkeypatch)
    readme = (root / "README.md").read_text(encoding="utf-8")
    write(root, "README.md", readme.replace("worktree: null", "worktree: repos/skills", 1))
    capsys.readouterr()
    assert check(root) == 1
    assert open_lines(capsys.readouterr().out) == ["OPEN: skills: worktree repos/skills remains"]


def test_check_abandoned_skips_the_merge(tmp_path, monkeypatch, capsys):
    root, _ = closable(tmp_path, monkeypatch, pr_state="OPEN", local_merged=False)
    assert task_run(root, "abandon", "--why", "Costs more than it saves. Details follow.") == 0
    capsys.readouterr()
    assert check(root) == 0
    today = datetime.date.today()
    lines = close_cli.closing.header(close_cli.status.Task(str(root)), today, "abc1234")
    assert "- **abandoned:** %s · Costs more than it saves." % today in lines


PR_FEATURE = "id: final-pr\ntitle: Final PR\nsize: S\nstatus: %s\nkind: pr\nrepo: skills\npr: " + PR % 1 + "\n"


def test_check_names_an_open_pr_feature(tmp_path, monkeypatch, capsys):
    root, _ = closable(tmp_path, monkeypatch)
    write(root, ".specs/features/final-pr/feature.yaml", PR_FEATURE % "approved")
    capsys.readouterr()
    assert check(root) == 1
    assert open_lines(capsys.readouterr().out) == ["OPEN: final-pr: PR feature is open"]
    write(root, ".specs/features/final-pr/feature.yaml", PR_FEATURE % "done")
    assert check(root) == 0


def test_check_abandoned_skips_an_open_pr_feature(tmp_path, monkeypatch, capsys):
    root, _ = closable(tmp_path, monkeypatch)
    write(root, ".specs/features/final-pr/feature.yaml", PR_FEATURE % "approved")
    assert task_run(root, "abandon", "--why", "Costs more than it saves.") == 0
    capsys.readouterr()
    assert check(root) == 0, capsys.readouterr().out


def test_check_status_failures(tmp_path, monkeypatch, capsys):
    root, _ = closable(tmp_path, monkeypatch)
    write(root, "pending.yaml", OPEN_PENDING.replace("status: open", "status: done"))
    capsys.readouterr()
    assert check(root) == 1
    lines = open_lines(capsys.readouterr().out)
    assert lines and all("P-1: status done needs 'closed'" in line for line in lines)


def test_check_lists_everything_and_refuses_non_task(tmp_path, monkeypatch, capsys):
    root, _ = closable(tmp_path, monkeypatch, pr_state="CLOSED")
    readme = (root / "README.md").read_text(encoding="utf-8")
    write(root, "README.md", readme.replace("worktree: null", "worktree: repos/app"))
    write(root, "decisions/D-02-name.yaml", D02)
    write(root, "validations/V-01-published.yaml", V01)
    capsys.readouterr()
    assert check(root) == 1
    lines = open_lines(capsys.readouterr().out)
    for expected in ("OPEN: skills: worktree repos/app remains", "OPEN: app: worktree repos/app remains",
                     "OPEN: F1.1-a: PR %s is CLOSED" % (PR % 1), "OPEN: D-02 is open", "OPEN: V-01 is pending"):
        assert expected in lines

    (root / "acs.yaml").unlink()
    capsys.readouterr()
    assert check(root) == 2
    assert capsys.readouterr().out == "ERROR: %s has no acs.yaml; not a task folder\n" % root


# ------------------------------------------------------------------ preview and archive (real git)

GITIGNORE = ("/tasks/*/*/repos/\n__pycache__/\n.pytest_cache/\n"
             "/tasks/*/*/validations/evidence/*/inputs/\n*.log\n/tasks/*/closed/*/files.zip\n")
KB = 1024


@pytest.fixture(scope="session")
def home_template(tmp_path_factory):
    """A real home repository whose .gitignore keeps evidence inputs, logs, caches and worktrees out."""
    base = tmp_path_factory.mktemp("home")
    root, nested = base / "home", base / "nested"
    for repo in (root, nested):
        repo.mkdir()
        subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True, capture_output=True,
                       stdin=subprocess.DEVNULL)
    with open(root / ".git" / "config", "a", encoding="utf-8") as f:  # the identity remove commits with
        f.write("[user]\n\tname = Test\n\temail = test@example.invalid\n")
    (root / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
    return base


@pytest.fixture
def nested_repo(home_template):
    """Copy the session's empty repository to `dest`, a nested repository inside the home."""
    return lambda dest: shutil.copytree(home_template / "nested", dest)


@pytest.fixture
def home_task(tmp_path, home_template):
    """A copy of the home with a task folder at tasks/app/2026-11-20-1000-x; returns the task folder."""
    home = tmp_path / "home"
    shutil.copytree(home_template / "home", home)
    root = home / "tasks" / "app" / "2026-11-20-1000-x"
    for rel, text in FILES.items():
        write(root, rel, text)
    return root


def put(root, rel, data):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def preview(root, *excludes):
    return close_cli.main([str(root), "preview"] + ["--exclude=%s" % g for g in excludes])


EVIDENCE = "validations/evidence/%s/inputs/%s"


def test_preview_lists_ignored_files(home_task, capsys):
    put(home_task, EVIDENCE % ("F1.2", "a.tgz"), b"a" * (2 * KB))
    put(home_task, "run.log", b"l" * 512)
    put(home_task, "scripts/__pycache__/m.cpython-312.pyc", b"p" * KB)
    put(home_task, ".pytest_cache/v/cache/nodeids", b"[]")
    put(home_task, "notes.txt", b"not ignored")
    before = sorted(p for p in home_task.parent.parent.parent.rglob("*") if ".git" not in p.parts)
    capsys.readouterr()
    assert preview(home_task) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "close preview: 2 files, 2.5 KB"
    assert "  run.log  512.0 B" in out
    assert "  %s  2.0 KB" % (EVIDENCE % ("F1.2", "a.tgz")) in out
    assert not any("__pycache__" in line or ".pytest_cache" in line or "notes.txt" in line for line in out)
    assert out[-1] == "archive: 2 entries, 2.5 KB; saved by dedup: 0.0 B"
    after = sorted(p for p in home_task.parent.parent.parent.rglob("*") if ".git" not in p.parts)
    assert after == before  # writes nothing


def test_preview_groups_duplicates(home_task, capsys):
    same = b"x" * (3 * KB)
    put(home_task, EVIDENCE % ("F1.2-AC12", "a.tgz"), same)
    put(home_task, EVIDENCE % ("F1.3-AC1", "b.tgz"), same)
    put(home_task, EVIDENCE % ("F1.3-AC2", "c.tar.gz"), same)
    put(home_task, "one.log", b"y" * KB)
    put(home_task, "two.log", b"y" * KB)
    put(home_task, "other.log", b"z" * KB)
    capsys.readouterr()
    assert preview(home_task) == 0
    out = capsys.readouterr().out
    assert ("duplicates 3.0 KB x3:\n  %s\n  %s\n  %s\n" % (
        EVIDENCE % ("F1.2-AC12", "a.tgz"), EVIDENCE % ("F1.3-AC1", "b.tgz"), EVIDENCE % ("F1.3-AC2", "c.tar.gz"))
        in out)
    assert "duplicates 1.0 KB x2:\n  one.log\n  two.log\n" in out
    assert out.count("duplicates ") == 2  # other.log is in no group
    # 3 KB x (3-1) + 1 KB x (2-1); the archive keeps one copy of each content
    assert out.splitlines()[-1] == "archive: 3 entries, 5.0 KB; saved by dedup: 7.0 KB"


def test_preview_exclude_drops_unread(home_task, capsys, monkeypatch):
    big = EVIDENCE % ("F1.4", "big.tgz")
    put(home_task, big, b"b" * (5 * KB))
    put(home_task, EVIDENCE % ("F1.5", "copy.tgz"), b"b" * (5 * KB))
    put(home_task, "keep.log", b"k" * KB)
    put(home_task, "drop.log", b"k" * KB)
    opened = []
    real_open = open

    def spy(file, *args, **kwargs):
        opened.append(os.path.basename(str(file)))
        return real_open(file, *args, **kwargs)
    monkeypatch.setattr("builtins.open", spy)
    capsys.readouterr()
    assert preview(home_task, "validations/evidence/F1.[45]/*", "drop.*") == 0
    monkeypatch.undo()
    out = capsys.readouterr().out
    assert "close preview: 4 files, 12.0 KB\n  keep.log  1.0 KB\n" in out
    assert ("dropped:\n  %s  1.0 KB\n  %s  5.0 KB\n  %s  5.0 KB\n" % (
        "drop.log", big, EVIDENCE % ("F1.5", "copy.tgz"))) in out
    assert "duplicates" not in out  # dropped copies form no group
    assert out.splitlines()[-1] == "archive: 1 entries, 1.0 KB; saved by dedup: 0.0 B"
    assert not {"big.tgz", "copy.tgz", "drop.log"} & set(opened)
    assert "keep.log" in opened


@pytest.mark.parametrize("command", ["preview", "archive"])
def test_preview_and_archive_refuse_worktree_and_nested_repo(home_task, nested_repo, capsys, command):
    readme = (home_task / "README.md").read_text(encoding="utf-8")
    write(home_task, "README.md", readme.replace("    main: true\n", "    main: true\n    worktree: repos/app\n"))
    nested_repo(home_task / "repos" / "app")
    put(home_task, "repos/app/code.py", b"x")
    put(home_task, "run.log", b"r")
    capsys.readouterr()
    assert close_cli.main([str(home_task), command]) == 1
    assert capsys.readouterr().out.splitlines() == [
        "OPEN: app: worktree repos/app remains", "OPEN: repos/app/ is a nested repository"]
    assert not (home_task.parent / "closed").exists()

    write(home_task, "README.md", readme)
    capsys.readouterr()
    assert close_cli.main([str(home_task), command]) == 1
    assert capsys.readouterr().out.splitlines() == ["OPEN: repos/app/ is a nested repository"]
    assert not (home_task.parent / "closed").exists()


def test_preview_and_archive_with_no_ignored_file(home_task, capsys):
    put(home_task, "scripts/__pycache__/m.pyc", b"p")
    capsys.readouterr()
    assert preview(home_task) == 0
    assert capsys.readouterr().out == "close preview: no ignored files\n"
    assert archive(home_task) == 0
    zip_path, manifest = closed_files(home_task)
    with zipfile.ZipFile(zip_path) as zf:
        assert zf.namelist() == []
    assert manifest == {"task": "2026-11-20-1000-x", "files": []}


def archive(root, *excludes):
    return close_cli.main([str(root), "archive"] + ["--exclude=%s" % g for g in excludes])


def closed_files(root):
    """files.zip and the parsed manifest.yaml of the task's closed folder."""
    closed = root.parent / "closed" / root.name
    return closed / "files.zip", yaml.safe_load((closed / "manifest.yaml").read_text(encoding="utf-8"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def test_archive_one_entry_per_sha256(home_task, capsys):
    same, log = b"x" * (3 * KB), b"y" * KB
    put(home_task, EVIDENCE % ("F1.2", "A.TGZ"), same)
    put(home_task, EVIDENCE % ("F1.3", "b.tgz"), same)
    put(home_task, "one.log", log)
    put(home_task, "two.log", log)
    put(home_task, EVIDENCE % ("F1.3", "README"), b"no suffix")
    capsys.readouterr()
    assert archive(home_task) == 0
    closed = home_task.parent / "closed" / home_task.name
    assert capsys.readouterr().out.splitlines() == [str(closed / "files.zip"), str(closed / "manifest.yaml")]
    with zipfile.ZipFile(closed / "files.zip") as zf:
        assert sorted(zf.namelist()) == sorted([sha(b"no suffix"), sha(log) + ".log", sha(same) + ".tgz"])
        assert zf.read(sha(same) + ".tgz") == same
        assert zf.read(sha(log) + ".log") == log
    assert not (closed / "files.zip.part").exists()


def test_archive_manifest_maps_every_path(home_task, capsys):
    same = b"x" * (3 * KB)
    a, b, big = EVIDENCE % ("F1.2", "a.tgz"), EVIDENCE % ("F1.3", "b.tgz"), EVIDENCE % ("F1.4", "big.tgz")
    put(home_task, a, same)
    put(home_task, b, same)
    put(home_task, big, b"g" * (5 * KB))
    capsys.readouterr()
    assert archive(home_task, "*/F1.4/*") == 0
    zip_path, manifest = closed_files(home_task)
    entry = sha(same) + ".tgz"
    assert manifest == {"task": "2026-11-20-1000-x", "files": [
        {"path": a, "entry": entry, "sha256": sha(same), "size": 3 * KB},
        {"path": b, "entry": entry, "sha256": sha(same), "size": 3 * KB},
        {"path": big, "size": 5 * KB, "dropped": True}]}
    with zipfile.ZipFile(zip_path) as zf:
        assert zf.namelist() == [entry]


def test_archive_stores_compressed_files(home_task, capsys):
    data = {name: name.encode("utf-8") * 200 for name in (
        "a.tgz", "b.gz", "c.xz", "d.zip", "e.bz2", "f.zst", "g.7z", "h.log", "i.txt", "j")}
    for name, content in data.items():
        put(home_task, EVIDENCE % ("F1.2", name), content)
    capsys.readouterr()
    assert archive(home_task) == 0
    zip_path, manifest = closed_files(home_task)
    kinds = {}
    with zipfile.ZipFile(zip_path) as zf:
        by_entry = {info.filename: info.compress_type for info in zf.infolist()}
    for row in manifest["files"]:
        kinds[os.path.basename(row["path"])] = by_entry[row["entry"]]
    stored = {"a.tgz", "b.gz", "c.xz", "d.zip", "e.bz2", "f.zst", "g.7z"}
    assert {n for n, k in kinds.items() if k == zipfile.ZIP_STORED} == stored
    assert {n for n, k in kinds.items() if k == zipfile.ZIP_DEFLATED} == set(data) - stored


def test_archive_refuses_existing_zip(home_task, capsys):
    put(home_task, "one.log", b"1")
    closed = home_task.parent / "closed" / home_task.name
    put(closed, "files.zip", b"earlier")
    capsys.readouterr()
    assert archive(home_task) == 1
    assert capsys.readouterr().out == "ERROR: %s exists\n" % (closed / "files.zip")
    assert (closed / "files.zip").read_bytes() == b"earlier"
    assert not (closed / "manifest.yaml").exists()


def test_archive_interrupted_leaves_no_zip(home_task, monkeypatch):
    put(home_task, "one.log", b"1")
    put(home_task, "two.log", b"2")
    closed = home_task.parent / "closed" / home_task.name
    real_write = zipfile.ZipFile.write  # an interruption mid-write can only be staged by patching it

    def interrupted(self, filename, arcname=None, **kwargs):
        if zipfile.ZipFile.write.calls:
            raise KeyboardInterrupt
        zipfile.ZipFile.write.calls.append(arcname)
        return real_write(self, filename, arcname, **kwargs)
    interrupted.calls = []
    monkeypatch.setattr(zipfile.ZipFile, "write", interrupted)
    with pytest.raises(KeyboardInterrupt):
        archive(home_task)
    monkeypatch.undo()
    assert not (closed / "files.zip").exists()  # an interrupted run leaves no zip that looks complete
    assert (closed / "files.zip.part").exists()
    assert not (closed / "manifest.yaml").exists()


# ------------------------------------------------------------------ write, remove and restore (real git)
# Real git (TESTING.md, Git rule 2): what these commands do is git's own behaviour, namely the paths
# `status --porcelain` reports, `git rm -r` with a pathspec commit, and `git checkout <sha> -- <folder>`.
# The repositories are built once per session and copied per test; each test adds at most two commits.

TASK_REL = ("tasks", "app", "2026-11-20-1000-x")
LONG = "D-01 decided " + "with a reason that runs on " * 6
CLOSING_FILES = {
    "README.md": ("---\nid: 2026-11-20-1000-x\ntitle: X\nlink: https://example.invalid/issue/1\nrepos:\n"
                  "  - name: app\n    main: true\n    branch: feat/x\n    merged: 2026-11-22\n"
                  "  - name: skills\n    branch: feat/y\n    target: custom\n    merged: 2026-11-21\n---\n\n# X\n"),
    "journal.yaml": (
        "- id: J-001\n  date: 2026-11-20\n  type: start\n  text: Task created from the request. More here.\n"
        "- id: J-002\n  date: 2026-11-20\n  type: note\n  text: Read the code.\n"
        "- id: J-003\n  date: 2026-11-21\n  type: decision\n  text: %s\n"
        "- id: J-004\n  date: 2026-11-21\n  type: build\n  text: \"Built T1\n  over two lines. Then T2.\"\n"
        "- id: J-005\n  date: 2026-11-23\n  type: correction\n  text: Fixed the date\n"
        "- id: J-006\n  date: 2026-11-23\n  type: context\n  text: Read the docs.\n") % LONG,
    ".specs/features/F1.1-a/feature.yaml": FILES[".specs/features/F1.1-a/feature.yaml"] + "pr: %s\n" % (PR % 1),
    ".specs/features/F1.2-b/feature.yaml": "id: F1.2-b\ntitle: B\nrepo: skills\nstatus: done\npr: %s\n" % (PR % 2),
    "pending.yaml": (
        "- id: P-1\n  with: [team]\n  action: Ask about D-02\n  refs: [D-02]\n  status: done\n"
        "  closed: 2026-11-21\n  link: https://example.invalid/c/1\n"
        "- id: P-2\n  with: [me]\n  action: Done already\n  status: done\n  closed: 2026-11-21\n"
        "- id: P-3\n  with: [ops, team]\n  action: Renew the VM\n  status: dropped\n  closed: 2026-11-22\n"),
}


def git(home, *args):
    return subprocess.run(["git", "-C", str(home)] + list(args), check=True, capture_output=True,
                          stdin=subprocess.DEVNULL, text=True).stdout.strip()


@pytest.fixture(scope="session")
def archived_template(home_template, tmp_path_factory):
    """A home whose task folder is committed whole and whose ignored files are archived in its closed folder;
    returns the home and the short sha of that commit."""
    home = tmp_path_factory.mktemp("archived") / "home"
    shutil.copytree(home_template / "home", home)
    root = home.joinpath(*TASK_REL)
    for rel, text in dict(FILES, **CLOSING_FILES).items():
        write(root, rel, text)
    put(root, "run.log", b"log")
    put(root, EVIDENCE % ("F1.2", "a.tgz"), b"a" * KB)
    git(home, "add", "-A")
    git(home, "commit", "-q", "-m", "task")
    sha = git(home, "rev-parse", "--short", "HEAD")
    assert archive(root) == 0
    return home, sha


@pytest.fixture
def archived(tmp_path, archived_template):
    """A copy of the archived home; returns its task folder and the sha of the commit that holds it."""
    home, sha = archived_template
    shutil.copytree(home, tmp_path / "home")
    return tmp_path.joinpath("home", *TASK_REL), sha


def write_record(root, *args):
    return close_cli.main([str(root), "write"] + list(args))


def closed_dir(root):
    return root.parent / "closed" / root.name


def closed_md(root):
    return (closed_dir(root) / "closed.md").read_text(encoding="utf-8")


def section(text, title):
    """The body of `## title`, up to the next `## ` heading."""
    return text.split("\n## %s\n\n" % title, 1)[1].split("\n## ", 1)[0]


def test_write_header(archived, capsys):
    root, sha = archived
    capsys.readouterr()
    assert write_record(root) == 0
    assert capsys.readouterr().out.splitlines() == [
        str(closed_dir(root) / name) for name in ("closed.md", "follow-ups.yaml")]
    assert not (closed_dir(root) / "pending.yaml").exists()
    today = datetime.date.today()
    assert closed_md(root).split("\n\n## Summary")[0] == (
        "# 2026-11-20-1000-x X\n\n"
        "- **link:** https://example.invalid/issue/1\n"
        "- **repos:** app (feat/x -> main), skills (feat/y -> custom)\n"
        "- **PRs:** %s, %s\n"
        "- **start:** 2026-11-20 · **end:** %s · **duration:** %d days\n"
        "- **sessions:** none\n"
        "- **restore:** %s") % (PR % 1, PR % 2, today, (today - datetime.date(2026, 11, 20)).days, sha)


def test_write_lists_the_sessions_in_first_use_order(archived):
    root, _ = archived
    write(root, "journal.yaml", (
        "- id: J-001\n  date: 2026-11-20\n  type: start\n  text: a\n  session: bbb\n"
        "- id: J-002\n  date: 2026-11-20\n  type: note\n  text: b\n"
        "- id: J-003\n  date: 2026-11-21\n  type: note\n  text: c\n  session: aaa\n"
        "- id: J-004\n  date: 2026-11-21\n  type: note\n  text: d\n  session: bbb\n"))
    git(root.parent.parent.parent, "commit", "-qam", "sessions")
    assert write_record(root) == 0
    header = closed_md(root).split("\n\n## Summary")[0].splitlines()
    assert header[-2:-1] == ["- **sessions:** bbb, aaa"]


def test_write_lists_a_pr_shared_by_features_once(archived):
    root, _ = archived
    write(root, ".specs/features/F1.2-b/feature.yaml", "id: F1.2-b\ntitle: B\nrepo: skills\nstatus: done\npr: %s\n" % (PR % 1))
    git(root.parent.parent.parent, "commit", "-qam", "one PR")
    assert write_record(root) == 0
    assert "- **PRs:** %s\n" % (PR % 1) in closed_md(root)


def test_write_timeline_from_journal(archived, capsys):
    root, _ = archived
    assert write_record(root) == 0
    assert section(closed_md(root), "Timeline") == (
        "### 2026-11-20\n\n"
        "- J-001 start: Task created from the request.\n\n"  # the first sentence only
        "### 2026-11-21\n\n"
        "- J-003 decision: %s...\n"  # cut at 120 characters
        "- J-004 build: Built T1 over two lines.\n"
        "- merge: skills merged into custom\n\n"
        "### 2026-11-22\n\n"
        "- merge: app merged into main\n\n"
        "### 2026-11-23\n\n"
        "- J-005 correction: Fixed the date\n") % LONG[:120].rstrip()  # J-002 note and J-006 context left out
    assert len(LONG.strip()) > 120


class StubTask:
    """The part of a loaded task `closing.timeline` reads: the journal, and no repo merged."""

    def __init__(self, journal):
        self.journal = journal

    def repos(self):
        return []


def test_timeline_maps_older_type_names():
    names = ["created", "decided", "decide", "consolidated", "planned", "built", "validated", "validate",
             "validation-run", "reviewed", "plan", "validation", "consolidate", "outbound", "note", "progress"]
    journal = [{"id": "J-%03d" % n, "date": "2026-11-20", "type": name, "text": name}
               for n, name in enumerate(names, 1)]
    assert close_cli.closing.timeline(StubTask(journal)) == [
        "### 2026-11-20", "",
        "- J-001 start: created", "- J-002 decision: decided", "- J-003 decision: decide",
        "- J-004 consolidate: consolidated", "- J-005 plan: planned", "- J-006 build: built",
        "- J-007 validation: validated", "- J-008 validation: validate", "- J-009 validation: validation-run",
        "- J-010 review: reviewed", "- J-011 plan: plan", "- J-012 validation: validation",
        "- J-013 consolidate: consolidate", "- J-014 outbound: outbound",
        ""]  # note and progress left out


def test_write_prose_placeholders_and_restore(archived, capsys):
    root, _ = archived
    assert write_record(root) == 0
    text = closed_md(root)
    assert section(text, "Summary") == "TODO\n"
    assert section(text, "Lessons") == "TODO\n"
    assert section(text, "Restore") == (
        "    python3 <skill-dir>/scripts/close.py tasks/app/closed/2026-11-20-1000-x restore\n")
    assert text.index("## Summary") < text.index("## Timeline") < text.index("## Lessons") < text.index("## Restore")


@pytest.mark.parametrize("case", ["modified", "untracked", "no manifest", "no zip", "closed.md exists"])
def test_write_refusals(archived, capsys, case):
    root, _ = archived
    closed = closed_dir(root)
    if case == "modified":
        write(root, "journal.yaml", "[]\n")
        expected = "ERROR: tasks/app/2026-11-20-1000-x/journal.yaml is not committed"
    elif case == "untracked":
        write(root, "notes/new.md", "x\n")
        expected = "ERROR: tasks/app/2026-11-20-1000-x/notes/new.md is not committed"
    elif case == "no manifest":
        (closed / "manifest.yaml").unlink()
        expected = "ERROR: %s is missing; run archive first" % (closed / "manifest.yaml")
    elif case == "no zip":
        (closed / "files.zip").unlink()
        expected = "ERROR: %s is missing; run archive first" % (closed / "files.zip")
    else:
        write(closed, "closed.md", "earlier\n")
        expected = "ERROR: %s exists" % (closed / "closed.md")
    before = {p.name: p.read_bytes() for p in closed.iterdir()}
    capsys.readouterr()
    assert write_record(root) == 1
    assert capsys.readouterr().out.splitlines() == [expected]
    assert {p.name: p.read_bytes() for p in closed.iterdir()} == before  # nothing written


def test_write_ignores_ignored_files(archived, capsys):
    root, _ = archived
    put(root, "late.log", b"written after the archive")  # git ignores it: not an uncommitted change
    assert write_record(root) == 0


def closed_yaml(root, name):
    return yaml.safe_load((closed_dir(root) / name).read_text(encoding="utf-8"))


def test_write_refuses_an_open_pending_item(archived, capsys):
    root, _ = archived
    write(root, "pending.yaml", OPEN_PENDING + OPEN_PENDING.replace("P-1", "P-2").replace("status: open", "status: done\n  closed: 2026-11-21")
          + OPEN_PENDING.replace("P-1", "P-3"))
    git(root, "commit", "-qam", "open items")
    before = sorted(p.name for p in closed_dir(root).iterdir())
    capsys.readouterr()
    assert write_record(root) == 1
    assert capsys.readouterr().out.splitlines() == ["ERROR: P-1 is open", "ERROR: P-3 is open"]
    assert sorted(p.name for p in closed_dir(root).iterdir()) == before


OPEN_FOLLOW_UPS = [
    {"id": "FU-2", "text": "Run it on a real task", "refs": ["V-01", "D-02"], "status": "open", "closed": None},
    {"id": "FU-5", "text": "Split the archive: one per repo", "refs": [], "status": "open", "closed": None}]


def test_write_carries_the_open_follow_ups(archived):
    root, _ = archived
    ended = [{"id": "FU-1", "text": "Done", "refs": [], "status": "done", "closed": "2026-11-22"},
             {"id": "FU-3", "text": "Gone", "refs": [], "status": "dropped", "closed": "2026-11-22"}]
    rows = [ended[0], OPEN_FOLLOW_UPS[0], ended[1], OPEN_FOLLOW_UPS[1]]
    write(root, "follow-ups.yaml", yaml.safe_dump(rows, sort_keys=False))
    git(root, "commit", "-qam", "follow-ups")
    assert write_record(root) == 0
    assert closed_yaml(root, "follow-ups.yaml") == OPEN_FOLLOW_UPS


def test_write_without_an_open_follow_up(archived):
    root, _ = archived
    (root / "follow-ups.yaml").unlink()
    git(root, "commit", "-qam", "no follow-ups.yaml")
    assert write_record(root) == 0
    assert (closed_dir(root) / "follow-ups.yaml").read_text(encoding="utf-8") == "[]\n"


def test_write_takes_no_follow_up_option(archived, capsys):
    root, _ = archived
    with pytest.raises(SystemExit) as exc:
        write_record(root, "--follow-up", "Split the archive")
    assert exc.value.code == 2 and "--follow-up" in capsys.readouterr().err
    assert not (closed_dir(root) / "closed.md").exists()


def test_texts_say_only_older_closed_folders_have_pending_items():
    def line_with(rel, words):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", rel)
        return next(line for line in open(path, encoding="utf-8") if words in line)
    assert "only a folder closed before" in line_with("reference/format.md", "A closed task leaves")
    assert "only a folder closed before" in line_with("steps/close.md", "of every closed task")


def test_no_text_names_the_follow_up_option():
    skill = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    texts = [os.path.join(folder, f) for folder, _, files in os.walk(skill) for f in files if f.endswith(".md")]
    assert texts and "--follow-up" not in close_cli.__doc__
    assert [t for t in texts if "--follow-up" in open(t, encoding="utf-8").read()] == []


def test_write_copies_judge_yaml(archived, capsys):
    root, _ = archived
    home = root.parents[2]
    write(root, "judge.yaml", verdicts(("spec", "pass", "agree"), ("findings", "escalate", None)))
    git(home, "add", "-A")
    git(home, "commit", "-q", "-m", "judge")
    capsys.readouterr()
    assert write_record(root) == 0
    copy = closed_dir(root) / "judge.yaml"
    assert str(copy) in capsys.readouterr().out.splitlines()
    assert copy.read_bytes() == (root / "judge.yaml").read_bytes()


# ------------------------------------------------------------------ remove

SUMMARY = "Closed after the merge."


@pytest.fixture(scope="session")
def recorded_template(archived_template, tmp_path_factory):
    """The archived home after write, with Summary and Lessons filled and the closed folder committed;
    returns the home and the short sha of the commit that holds the whole task folder."""
    src, sha = archived_template
    home = tmp_path_factory.mktemp("recorded") / "home"
    shutil.copytree(src, home)
    root = home.joinpath(*TASK_REL)
    assert write_record(root) == 0
    md = closed_dir(root) / "closed.md"
    text = md.read_text(encoding="utf-8")
    assert text.count("\nTODO\n") == 2
    md.write_text(text.replace("\nTODO\n", "\n%s\n" % SUMMARY), encoding="utf-8", newline="\n")
    git(home, "add", "tasks/app/closed")
    git(home, "commit", "-q", "-m", "docs(x): record the closed task")
    return home, sha


@pytest.fixture
def recorded(tmp_path, recorded_template):
    """A copy of the recorded home; returns its task folder and the sha of the commit that holds it whole."""
    home, sha = recorded_template
    shutil.copytree(home, tmp_path / "home")
    return tmp_path.joinpath("home", *TASK_REL), sha


def remove(root):
    return close_cli.main([str(root), "remove"])


def tree(path):
    return sorted(str(p.relative_to(path)) for p in path.rglob("*"))


def test_remove_leaves_only_closed_folder(recorded, capsys):
    root, _ = recorded
    home = root.parent.parent.parent
    closed_before = tree(closed_dir(root))
    capsys.readouterr()
    assert remove(root) == 0
    assert not root.exists()  # its ignored files (run.log, the evidence inputs) included
    assert tree(closed_dir(root)) == closed_before
    assert git(home, "status", "--porcelain", "--untracked-files=all") == ""
    assert git(home, "log", "-1", "--format=%s") == "docs(x): remove the closed task folder"
    assert git(home, "show", "--stat", "--format=", "HEAD").count("tasks/app/2026-11-20-1000-x/") > 0
    assert "tasks/app/closed/" not in git(home, "show", "--stat", "--format=", "HEAD")
    assert git(home, "ls-tree", "-r", "--name-only", "HEAD", "tasks/app/2026-11-20-1000-x") == ""
    assert capsys.readouterr().out == "removed %s in %s\n" % (root, git(home, "rev-parse", "--short", "HEAD"))


@pytest.mark.parametrize("case", ["todo", "uncommitted record", "untracked in closed", "uncommitted task",
                                  "changed since restore", "no zip"])
def test_remove_refuses_todo_or_uncommitted(recorded, capsys, case):
    root, restore_sha = recorded
    home, closed = root.parent.parent.parent, closed_dir(root)
    md = closed / "closed.md"
    if case == "todo":
        md.write_text(md.read_text(encoding="utf-8").replace(SUMMARY, "TODO", 1), encoding="utf-8")
        git(home, "commit", "-qam", "back to TODO")
        expected = ["ERROR: %s still has a TODO line; fill Summary and Lessons and commit" % md]
    elif case == "uncommitted record":
        md.write_text(md.read_text(encoding="utf-8") + "more\n", encoding="utf-8")
        expected = ["ERROR: tasks/app/closed/2026-11-20-1000-x/closed.md is not committed"]
    elif case == "untracked in closed":
        write(closed, "extra.md", "x\n")
        expected = ["ERROR: tasks/app/closed/2026-11-20-1000-x/extra.md is not committed"]
    elif case == "uncommitted task":
        write(root, "notes.md", "x\n")
        expected = ["ERROR: tasks/app/2026-11-20-1000-x/notes.md is not committed"]
    elif case == "changed since restore":  # a note committed after write: restore would lose it
        write(root, "journal.yaml", (root / "journal.yaml").read_text(encoding="utf-8") + "# later\n")
        git(home, "commit", "-qam", "a late note")
        expected = ["ERROR: %s changed since the restore commit %s, which restore would bring back"
                    % (root, restore_sha)]
    else:
        (closed / "files.zip").unlink()
        expected = ["ERROR: %s is missing; run archive and write first" % (closed / "files.zip")]
    head, before = git(home, "rev-parse", "HEAD"), tree(root)
    capsys.readouterr()
    assert remove(root) == 1
    assert capsys.readouterr().out.splitlines() == expected
    assert tree(root) == before and git(home, "rev-parse", "HEAD") == head  # removed nothing


TGZ_ENTRY = sha(b"a" * KB) + ".tgz"
ZIP_ERRORS = {"missing": "files.zip: %s missing" % TGZ_ENTRY, "mismatch": "files.zip: %s sha256 mismatch" % TGZ_ENTRY,
              "not a zip": "files.zip: not a zip file"}


def corrupt_zip(zip_path, case):
    """Rewrite files.zip (ignored, so git stays clean) without the .tgz entry, with other bytes in it, or as junk."""
    if case == "not a zip":
        zip_path.write_bytes(b"not a zip")
        return
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr(sha(b"log") + ".log", b"log")
        if case == "mismatch":
            zf.writestr(TGZ_ENTRY, b"b" * KB)


@pytest.mark.parametrize("case", list(ZIP_ERRORS))
def test_remove_refuses_corrupt_zip(recorded, capsys, case):
    root, _ = recorded
    home = root.parent.parent.parent
    corrupt_zip(closed_dir(root) / "files.zip", case)
    head, before = git(home, "rev-parse", "HEAD"), tree(root)
    capsys.readouterr()
    assert remove(root) == 1
    assert capsys.readouterr().out.splitlines() == ["ERROR: " + ZIP_ERRORS[case]]
    assert tree(root) == before and git(home, "rev-parse", "HEAD") == head


@pytest.mark.parametrize("command", ["write", "remove"])
def test_write_and_remove_refuse_non_task(tmp_path, capsys, command):
    capsys.readouterr()
    assert close_cli.main([str(tmp_path), command]) == 2
    assert capsys.readouterr().out == "ERROR: %s has no acs.yaml; not a task folder\n" % tmp_path


# ------------------------------------------------------------------ restore

def restore(closed):
    return close_cli.main([str(closed), "restore"])


def contents(path):
    return {str(p.relative_to(path)): p.read_bytes() for p in path.rglob("*") if p.is_file()}


def test_restore_recreates_every_file(recorded, capsys):
    root, sha = recorded
    home, closed = root.parent.parent.parent, closed_dir(root)
    whole = contents(root)
    assert remove(root) == 0
    manifest = closed / "manifest.yaml"  # a dropped path keeps only its size: restore leaves it out
    manifest.write_text(manifest.read_text(encoding="utf-8") + "- path: gone.log\n  size: 4\n  dropped: true\n",
                        encoding="utf-8", newline="\n")
    closed_before, head = contents(closed), git(home, "rev-parse", "HEAD")
    capsys.readouterr()
    assert restore(closed) == 0
    assert capsys.readouterr().out == "restored %s from %s; 2 files extracted\n" % (root, sha)
    assert contents(root) == whole  # tracked files from the commit, run.log and the evidence from files.zip
    assert {"run.log", os.path.join(*EVIDENCE.split("/")) % ("F1.2", "a.tgz")} <= set(whole)
    assert contents(closed) == closed_before  # the closed folder stays
    assert git(home, "rev-parse", "HEAD") == head  # commits nothing


@pytest.mark.parametrize("case", ["task exists", "no restore line", "no closed.md", "no manifest", "no zip",
                                  "mismatch", "not a zip"])
def test_restore_refusals(recorded, capsys, case):
    root, _ = recorded
    closed = closed_dir(root)
    md = closed / "closed.md"
    if case == "task exists":
        before = contents(root)
        expected = "ERROR: %s exists" % root
    else:
        assert remove(root) == 0
        text = md.read_text(encoding="utf-8")
        assert text.count("- **restore:** ") == 1
        if case == "no restore line":
            md.write_text("\n".join(line for line in text.split("\n") if not line.startswith("- **restore:** ")),
                          encoding="utf-8")
            expected = "ERROR: %s has no restore: line" % md
        elif case == "no closed.md":
            md.unlink()
            expected = "ERROR: %s has no restore: line" % md
        elif case in ("no manifest", "no zip"):
            gone = closed / ("manifest.yaml" if case == "no manifest" else "files.zip")
            gone.unlink()
            expected = "ERROR: %s is missing" % gone
        else:  # each extracted file is checked against its sha256 before anything is written
            corrupt_zip(closed / "files.zip", case)
            expected = "ERROR: " + ZIP_ERRORS[case]
    capsys.readouterr()
    assert restore(closed) == 1
    assert capsys.readouterr().out.splitlines() == [expected]
    if case == "task exists":
        assert contents(root) == before
    else:
        assert not root.exists()  # writes nothing


# ---------------------------------------------------------------- open items of closed tasks

def closed_task(home, repo, name, pending=(), follow_ups=()):
    """A closed folder home/tasks/<repo>/closed/<name>/ with the given pending.yaml and follow-ups.yaml rows."""
    folder = home / "tasks" / repo / "closed" / name
    folder.mkdir(parents=True)
    for file, rows in (("pending.yaml", pending), ("follow-ups.yaml", follow_ups)):
        (folder / file).write_text(yaml.safe_dump(list(rows), sort_keys=False), encoding="utf-8", newline="\n")
    return folder


def p_item(n, status="open", action="Ask about the archive", who=("team",)):
    return {"id": f"P-{n}", "with": list(who), "action": action, "status": status}


def fu_item(n, status="open", text="Run the close on a real task"):
    return {"id": f"FU-{n}", "text": text, "refs": [], "status": status, "closed": None}


def open_items(home, capsys):
    capsys.readouterr()
    code = close_cli.main(["--home", str(home), "--open-items"])
    return code, capsys.readouterr().out.splitlines()


def test_open_items_lists_open_by_repo_and_task(tmp_path, capsys):
    home = tmp_path / "home"
    closed_task(home, "skills", "2026-11-27-1610-task-close",
                pending=[p_item(1), p_item(2, status="done")],
                follow_ups=[fu_item(1), fu_item(2, status="dropped"), fu_item(3, text="Split the archive")])
    closed_task(home, "skills", "2026-11-20-0900-all-closed", pending=[p_item(1, status="dropped")],
                follow_ups=[fu_item(1, status="done")])
    closed_task(home, "app", "2026-11-25-1000-export", follow_ups=[fu_item(1, text="Export to CSV too")])
    closed_task(home, "app", "2026-11-02-0800-login", pending=[p_item(4, action="Ask for the VM", who=("ops", "qa"))])
    closed_task(home, "done-repo", "2026-11-01-0800-old", pending=[p_item(1, status="done")])
    (home / "tasks" / "skills" / "2026-11-28-1200-active").mkdir()  # an active task is not read
    assert open_items(home, capsys) == (0, [
        "app",
        "  2026-11-02-0800-login",
        "    P-4 Ask for the VM (with: ops, qa)",
        "  2026-11-25-1000-export",
        "    FU-1 Export to CSV too",
        "skills",
        "  2026-11-27-1610-task-close",
        "    P-1 Ask about the archive (with: team)",
        "    FU-1 Run the close on a real task",
        "    FU-3 Split the archive",
    ])


def test_open_items_none(tmp_path, capsys):
    home = tmp_path / "home"
    (home / "tasks" / "skills" / "2026-11-28-1200-active").mkdir(parents=True)
    assert open_items(home, capsys) == (0, ["open items: none"])  # no closed folder at all
    closed_task(home, "skills", "2026-11-27-1610-task-close", pending=[p_item(1, status="done")],
                follow_ups=[fu_item(1, status="dropped")])
    (home / "tasks" / "skills" / "closed" / "2026-11-26-0900-bare").mkdir()  # a closed folder with neither file
    assert open_items(home, capsys) == (0, ["open items: none"])


def test_open_items_broken_yaml_is_one_error(tmp_path, capsys):
    home = tmp_path / "home"
    folder = closed_task(home, "skills", "2026-11-27-1610-task-close", follow_ups=[fu_item(1)])
    (folder / "pending.yaml").write_text("- id: P-1\n  action: [unclosed\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        close_cli.main(["--home", str(home), "--open-items"])
    assert str(exc.value).startswith(f"{folder / 'pending.yaml'} is not valid YAML")


@pytest.mark.parametrize("config", ["home", "tilde", "no home", "no file"])
def test_open_items_home_from_config_or_refused(tmp_path, monkeypatch, capsys, config):
    home = tmp_path / "home"
    closed_task(home, "skills", "2026-11-27-1610-task-close", follow_ups=[fu_item(1)])
    cfg = tmp_path / "config.yaml"
    monkeypatch.setattr(close_cli.target, "CONFIG", str(cfg))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    if config == "home":
        cfg.write_text(f"home: {home.as_posix()}\n", encoding="utf-8")
    elif config == "tilde":
        cfg.write_text("home: ~/home\n", encoding="utf-8")
    elif config == "no home":
        cfg.write_text("other: 1\n", encoding="utf-8")
    listed = ["skills", "  2026-11-27-1610-task-close", "    FU-1 Run the close on a real task"]
    capsys.readouterr()
    code = close_cli.main(["--open-items"])
    out = capsys.readouterr().out.splitlines()
    if config in ("home", "tilde"):
        assert (code, out) == (0, listed)
        # --home wins over config.yaml
        assert open_items(tmp_path / "elsewhere", capsys) == (0, ["open items: none"])
    else:
        assert (code, out) == (2, ["ERROR: no home; set home in config.yaml or pass --home"])


PENDING_TEXT = ("# kept as written\n"
                "- id: P-1\n  with: [team]\n  action: Ask about the archive  # why\n  status: open\n"
                "- id: P-2\n  with: [ops]\n  action: Ask for the VM\n  status: open\n")
FOLLOW_UPS_TEXT = ("- id: FU-1\n  text: Run the close on a real task\n  refs: [V-05]\n  status: open\n  closed: null\n"
                   "- id: FU-2\n  text: Split the archive\n  refs: []\n  status: open\n  closed: null\n")
TASK = "2026-11-27-1610-task-close"


def texts_home(tmp_path):
    """A home with one closed task whose pending.yaml and follow-ups.yaml are written as text, comments included."""
    folder = tmp_path / "home" / "tasks" / "skills" / "closed" / TASK
    folder.mkdir(parents=True)
    (folder / "pending.yaml").write_text(PENDING_TEXT, encoding="utf-8", newline="\n")
    (folder / "follow-ups.yaml").write_text(FOLLOW_UPS_TEXT, encoding="utf-8", newline="\n")
    return tmp_path / "home", folder


def close_item(home, capsys, *args):
    capsys.readouterr()
    code = close_cli.main(["--home", str(home), "--close-item", *args])
    return code, capsys.readouterr().out.splitlines()


@pytest.mark.parametrize("task", [TASK, "task-close"])
def test_close_item_writes_origin_file(tmp_path, capsys, task):
    home, folder = texts_home(tmp_path)
    today = datetime.date.today().isoformat()
    assert close_item(home, capsys, task, "P-1") == (0, ["P-1 done"])
    assert (folder / "pending.yaml").read_text(encoding="utf-8") == PENDING_TEXT.replace(
        "  status: open\n- id: P-2", f"  status: done\n  closed: {today}\n- id: P-2")
    assert close_item(home, capsys, task, "FU-2", "--status", "dropped") == (0, ["FU-2 dropped"])
    assert (folder / "follow-ups.yaml").read_text(encoding="utf-8") == FOLLOW_UPS_TEXT.replace(
        "  text: Split the archive\n  refs: []\n  status: open\n  closed: null\n",
        f"  text: Split the archive\n  refs: []\n  status: dropped\n  closed: {today}\n")
    assert open_items(home, capsys) == (0, ["skills", f"  {TASK}", "    P-2 Ask for the VM (with: ops)",
                                            "    FU-1 Run the close on a real task"])


@pytest.mark.parametrize("case", ["no task", "two tasks", "no id", "not an item id", "no file", "already closed"])
def test_close_item_refusals(tmp_path, capsys, case):
    home, folder = texts_home(tmp_path)
    task, ident = "task-close", "FU-1"
    if case == "no task":
        task = "nothing-here"
        expected = "ERROR: no closed task matches nothing-here"
    elif case == "two tasks":
        other = home / "tasks" / "app" / "closed" / "2026-11-02-0800-task-close"
        other.mkdir(parents=True)
        expected = f"ERROR: task-close matches more than one closed task: {other}, {folder}"
    elif case == "no id":
        ident = "FU-9"
        expected = "ERROR: FU-9 is not defined in follow-ups.yaml"
    elif case == "not an item id":
        ident = "D-01"
        expected = "ERROR: D-01 is neither a P-n nor an FU-n"
    elif case == "no file":
        (folder / "follow-ups.yaml").unlink()
        expected = "ERROR: FU-1 is not defined in follow-ups.yaml"
    else:
        assert close_item(home, capsys, task, ident, "--status", "dropped")[0] == 0
        expected = "ERROR: FU-1 is already dropped"
    before = {p.name: p.read_text(encoding="utf-8") for p in folder.iterdir()}
    assert close_item(home, capsys, task, ident) == (1, [expected])
    assert {p.name: p.read_text(encoding="utf-8") for p in folder.iterdir()} == before  # writes nothing


# ------------------------------------------------------------------ retro

CATEGORIES = ("spec", "build-ask", "findings", "manual-checks", "pr-open", "feedback", "close")


def verdicts(*rows):
    """judge.yaml text, one entry per (stop, verdict, user_answer[, date[, user_note]])."""
    out = []
    for n, row in enumerate(rows, 1):
        stop, ruling, answer = row[:3]
        date = row[3] if len(row) > 3 else "2026-12-01"
        note = f'  user_note: "{row[4]}"\n' if len(row) > 4 else ""
        out.append(f"- id: JV-{n:03d}\n  date: {date}\n  stop: {stop}\n  target: F1.1-a\n  mode: shadow\n"
                   f"  model: opus\n  verdict: {ruling}\n  reason: r\n"
                   f"  signals: {'[doubt]' if ruling == 'escalate' else '[]'}\n"
                   f"  notes: {'[n]' if ruling == 'pass-with-notes' else '[]'}\n"
                   f"  user_answer: {answer or 'null'}\n{note}")
    return "\n".join(out)


def retro(root, capsys):
    capsys.readouterr()
    code = close_cli.main([str(root), "retro"])
    return code, capsys.readouterr().out.splitlines()


def rows(lines):
    """{category: the columns after it} of the table rows."""
    return {line.split()[0]: line.split()[1:] for line in lines if line.split() and line.split()[0] in CATEGORIES}


def test_retro_prints_a_row_per_category(task, capsys, autonomy_file):
    autonomy_file.write_text(open(conftest.autonomy.EXAMPLE, encoding="utf-8").read().replace(
        "spec:          {mode: shadow", "spec:          {mode: auto"), encoding="utf-8")
    write(task, "judge.yaml", verdicts(("spec", "pass", "agree"), ("spec", "pass-with-notes", "agree"),
                                       ("findings", "pass", "agree"), ("findings", "pass-with-notes", "disagree"),
                                       ("close", "pass", None)))
    write(task.parent.parent / "web" / "2026-11-25-0900-y", "judge.yaml",
          verdicts(("spec", "escalate", "disagree")))
    before = {p: p.stat().st_mtime_ns for p in task.parent.parent.rglob("*")}
    code, lines = retro(task, capsys)
    assert code == 0
    assert lines[0] == "retro: 4 answered in this task, 5 in 2 tasks of the home"
    table = rows(lines)
    assert list(table) == list(CATEGORIES)
    assert table["spec"][:6] == ["auto", "2/2", "100%", "2/3", "67%", "0"]
    assert table["findings"][:6] == ["shadow", "1/2", "50%", "1/2", "50%", "1"]
    assert table["close"][:6] == ["shadow", "0/0", "-", "0/0", "-", "0"]
    assert {p: p.stat().st_mtime_ns for p in task.parent.parent.rglob("*")} == before


AGREE, MISS, ESCALATED = ("spec", "pass", "agree"), ("spec", "pass-with-notes", "disagree"), \
    ("spec", "escalate", "disagree")


def proposal(task, capsys, answers):
    write(task, "judge.yaml", verdicts(*answers))
    code, lines = retro(task, capsys)
    assert code == 0
    return " ".join(rows(lines)["spec"][6:])


@pytest.mark.parametrize("answers, expected", [
    ([AGREE] * 15, "leave shadow"),
    ([AGREE] * 14, "- (14 of 15)"),
    ([AGREE] * 18 + [ESCALATED] * 2, "leave shadow"),
    ([AGREE] * 17 + [ESCALATED] * 3, "- (20 of 15)"),
    ([AGREE] * 15 + [MISS], "- (16 of 15)"),
    ([AGREE] * 14 + [MISS] + [AGREE] * 10, "leave shadow"),
], ids=["15 agree", "14 answered", "90%", "85%", "a miss in the last 10", "a miss before the last 10"])
def test_retro_proposes_leaving_shadow_at_the_threshold(task, capsys, answers, expected):
    assert proposal(task, capsys, answers) == expected


@pytest.mark.parametrize("answers, expected", [
    ([AGREE] * 15, "-"),
    ([AGREE] * 15 + [MISS], "back to shadow"),
    ([AGREE] * 5, "back to shadow"),
    ([AGREE] * 17 + [ESCALATED] * 3, "back to shadow"),
], ids=["still meets it", "a sampled miss", "under 15 answered", "85%"])
def test_retro_proposes_back_to_shadow_on_a_miss(task, capsys, autonomy_file, answers, expected):
    task_run(task, "autonomy", "--stop", "spec", "--mode", "auto")
    assert proposal(task, capsys, answers) == expected


def test_retro_lists_this_tasks_disagreements(task, capsys):
    write(task, "judge.yaml", verdicts(("spec", "pass", "agree"), ("findings", "pass-with-notes", "disagree",
                                                                   "2026-12-02", "N3 asked for a split")))
    write(task.parent.parent / "web" / "2026-11-25-0900-y", "judge.yaml",
          verdicts(("spec", "pass", "disagree", "2026-12-01", "from another task")))
    code, lines = retro(task, capsys)
    assert code == 0
    assert lines[lines.index("disagreements:") + 1:] == [
        "  JV-002 findings F1.1-a · pass-with-notes · N3 asked for a split"]
    write(task, "judge.yaml", verdicts(("spec", "pass", "agree")))
    assert retro(task, capsys)[1][-1] == "disagreements: none"


def test_retro_counts_every_task_of_the_home_once(task, capsys):
    home = task.parent.parent
    write(task, "judge.yaml", verdicts(("spec", "pass", "agree", "2026-12-03")))
    write(home / "app" / "closed" / task.name, "judge.yaml", verdicts(*[("spec", "pass", "disagree")] * 5))
    write(home / "web" / "closed" / "2026-11-30-0900-z", "judge.yaml",
          verdicts(("spec", "pass", "disagree", "2026-12-01")))
    write(home / "web" / "2026-11-01-0900-b", "judge.yaml", verdicts(*[("spec", "pass", "agree", "2026-12-02")] * 10))
    code, lines = retro(task, capsys)
    assert code == 0
    assert lines[0] == "retro: 1 answered in this task, 12 in 3 tasks of the home"
    assert rows(lines)["spec"][3:6] == ["11/12", "92%", "0"]  # the oldest by date is the miss, out of the last 10


@pytest.mark.parametrize("own", [None, verdicts(("spec", "pass", None))], ids=["no file", "none answered"])
def test_retro_with_no_judged_stops(task, capsys, own):
    if own:
        write(task, "judge.yaml", own)
    write(task.parent.parent / "web" / "2026-11-25-0900-y", "judge.yaml", verdicts(("spec", "pass", "agree")))
    assert retro(task, capsys) == (0, ["retro: no judged stops in this task"])


def test_retro_warns_on_an_unreadable_judge_yaml(task, capsys):
    write(task, "judge.yaml", verdicts(("spec", "pass", "agree")))
    broken = task.parent.parent / "web" / "2026-11-25-0900-y"
    write(broken, "judge.yaml", "- id: [JV-001\n")
    code, lines = retro(task, capsys)
    assert code == 0
    assert lines[0].startswith(f"WARNING: {broken / 'judge.yaml'} left out: ")
    assert lines[1] == "retro: 1 answered in this task, 1 in 1 task of the home"
    assert rows(lines)["spec"][3:5] == ["1/1", "100%"]


def test_retro_refuses_an_invalid_autonomy_yaml(task, capsys, autonomy_file):
    write(task, "judge.yaml", verdicts(("spec", "pass", "agree")))
    autonomy_file.write_text("spec: {mode: wild, model: opus}\n", encoding="utf-8")
    capsys.readouterr()
    assert task_run(task, "autonomy") == 1
    refused = capsys.readouterr().out.splitlines()
    assert retro(task, capsys) == (1, refused)
