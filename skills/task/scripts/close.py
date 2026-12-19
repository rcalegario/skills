#!/usr/bin/env python3
"""close.py - closes a finished /task folder.

Usage:
    python close.py [task-dir] check
    python close.py [task-dir] retro
    python close.py [task-dir] preview [--exclude GLOB]...
    python close.py [task-dir] archive [--exclude GLOB]...
    python close.py [task-dir] write
    python close.py [task-dir] remove
    python close.py <closed-dir> restore
    python close.py [--home DIR] --open-items
    python close.py [--home DIR] --close-item <task> <id> [--status done|dropped]

`check` lists everything still open in the task, one `OPEN:` line each, and exits 1 when there is any:
a README repo that still has a worktree, a PR or local branch not in its target (asked of gh and git now,
even when the README records `merged`; not asked of an abandoned task), a PR's own feature not done
(not in an abandoned task either), a decision open or proposed,
a validation neither passed nor dropped (an item's pr_note does not excuse it), a pending item
still open (an abandoned task's too), and each failure of the status.py checks. An open follow-up does not hold it.
Exits 0 when nothing is open, 2 on a folder that is not a task. The folder layout is in ../reference/format.md.

`retro` prints, per judge category, the owner's agreement with the judge in this task and in every
task of the home, and the misses among the last answers; it writes nothing. Exit 1 on an invalid autonomy.yaml.

`preview [--exclude G]...` lists the files git ignores in the task folder (caches left out), the groups
of files with the same content, the files an --exclude glob drops, and what one copy per content saves;
it writes nothing. A README worktree or a nested repository stops it with exit 1.

`archive [--exclude G]...`, after the same refusals, writes ../closed/<task>/files.zip, one entry per
content named <sha256><suffix> (already compressed suffixes stored, the rest deflated), through
files.zip.part, and manifest.yaml mapping every path to its entry; an existing files.zip is refused.

`write`, after archive and on a committed task folder, writes ../closed/<task>/closed.md: the header from the
README and the features, the timeline from the journal, TODO under Summary and Lessons, and the restore command; follow-ups.yaml
with the open FU-n, ids unchanged; and a copy of judge.yaml when the task has one, for later retros. It refuses a task
with an open pending item.

`remove`, once closed.md has no TODO line, the closed folder is committed and files.zip holds every manifest
entry with its sha256, runs git rm -r on the task folder, deletes what is left of it and commits the removal.

`restore`, given the closed folder, checks out the task folder from the restore: commit of closed.md and
extracts every kept manifest path from files.zip (sha256 checked first); it commits nothing.

`--open-items` lists the P-n and FU-n still open in every <home>/tasks/<repo>/closed/<task>/, grouped by repo
and task; the home is --home, else home of the skill's config.yaml, and exit 2 without either.
`--close-item <task> <id>`, <task> being a closed folder's name or slug, writes status (done by default) and
closed: <today> on the P-n in its pending.yaml or the FU-n in its follow-ups.yaml; it commits nothing.
"""
import argparse
import os
import sys
from typing import Callable, Optional

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))

import status  # noqa: E402  (by name: close.py runs only as a script, whose folder Python puts on sys.path)
from lib import modules  # noqa: E402
from lib import yamlio  # noqa: E402

# Loaded by file path, never through sys.path (see the skill's CLAUDE.md).
commands = modules.load(os.path.join(HERE, "commands.py"), "task_commands")  # unmerged(), shared with merged
archive = modules.load(os.path.join(HERE, "archive.py"), "task_archive")
closing = modules.load(os.path.join(HERE, "closing.py"), "task_closing")
retro = modules.load(os.path.join(HERE, "retro.py"), "task_retro")
target = modules.load(os.path.join(HERE, "target.py"), "task_target")  # home_dir

OPEN_DECISION = ("open", "proposed")
CLOSED_VALIDATION = ("passed", "dropped")


def still_open(task) -> list[str]:
    """One line per thing that keeps the loaded task from closing; [] when nothing does."""
    repos = task.repos()
    out = [f"{r.get('name')}: worktree {r.get('worktree')} remains" for r in repos if r.get("worktree")]
    if not task.readme().get("abandoned"):
        for repo in repos:
            out += commands.unmerged(repo, task.features)
        out += [f"{f}: PR feature is open" for f in commands.open_pr_features(task.features)]
    out += [f"{d} is {dec.get('status')}" for d, dec in sorted(task.decisions.items())
            if dec.get("status") in OPEN_DECISION]
    out += [f"{v} is {val.get('status')}" for v, val in sorted(task.validations.items())
            if val.get("status") not in CLOSED_VALIDATION]
    out += closing.open_pending(task)
    task.check()
    return out + list(task.failures)


def print_open(lines: list[str]) -> int:
    for line in lines:
        print(f"OPEN: {line}")
    return 1


def cmd_check(root: str, _args: argparse.Namespace) -> int:
    lines = still_open(status.Task(root))
    if lines:
        return print_open(lines)
    print("close check: nothing open")
    return 0


def cmd_retro(root: str, _args: argparse.Namespace) -> int:
    try:
        print("\n".join(retro.lines(root)))
    except retro.autonomy.Invalid as exc:
        print(f"ERROR: {exc}")
        return 1
    return 0


def cmd_preview(root: str, args: argparse.Namespace) -> int:
    p = archive.plan(root, status.Task(root).repos(), args.exclude)
    if p.open_lines:
        return print_open(p.open_lines)
    print("\n".join(archive.preview_lines(p)))
    return 0


def cmd_archive(root: str, args: argparse.Namespace) -> int:
    p = archive.plan(root, status.Task(root).repos(), args.exclude)
    if p.open_lines:
        return print_open(p.open_lines)
    closed = archive.closed_folder(root)
    if os.path.exists(os.path.join(closed, "files.zip")):
        print(f"ERROR: {os.path.join(closed, 'files.zip')} exists")
        return 1
    print("\n".join(archive.write(root, p, closed)))
    return 0


def print_lines(lines_of: Callable[[], list[str]]) -> int:
    """Print what a closing command returns, exit 0; on closing.Refused, one ERROR line per reason, exit 1."""
    try:
        lines = lines_of()
    except closing.Refused as exc:
        for reason in exc.reasons:
            print(f"ERROR: {reason}")
        return 1
    print("\n".join(lines))
    return 0


def cmd_write(root: str, _args: argparse.Namespace) -> int:
    return print_lines(lambda: closing.write(status.Task(root)))


def cmd_remove(root: str, _args: argparse.Namespace) -> int:
    return print_lines(lambda: closing.remove(root))


def cmd_restore(closed: str, _args: argparse.Namespace) -> int:
    return print_lines(lambda: closing.restore(closed))


COMMANDS = {"check": cmd_check, "retro": cmd_retro, "preview": cmd_preview, "archive": cmd_archive,
            "write": cmd_write, "remove": cmd_remove, "restore": cmd_restore}
NOT_ON_TASK = {"restore"}  # runs on the closed folder, once the task folder is gone


def run_on_home(args: argparse.Namespace) -> int:
    home = target.home_dir(args.home)
    if not home:
        print("ERROR: no home; set home in config.yaml or pass --home")
        return 2
    if args.open_items:
        return print_lines(lambda: closing.open_items(home))
    task, ident = args.close_item
    return print_lines(lambda: closing.close_item(home, task, ident, args.status))


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("task", nargs="?", default=".")
    ap.add_argument("--home", metavar="DIR", help="the home for --open-items (default: home of config.yaml)")
    ap.add_argument("--open-items", action="store_true",
                    help="list the open P-n and FU-n of every closed task, by repo and task")
    ap.add_argument("--close-item", nargs=2, metavar=("TASK", "ID"),
                    help="close item ID (P-n or FU-n) of the closed task TASK (folder name or slug)")
    ap.add_argument("--status", choices=("done", "dropped"), default="done", help="with --close-item")
    sub = ap.add_subparsers(dest="command")
    sub.add_parser("check")
    sub.add_parser("retro")
    for name in ("preview", "archive"):
        sub.add_parser(name).add_argument("--exclude", action="append", default=[], metavar="GLOB",
                                          help="drop the files whose task-relative path matches (repeatable)")
    sub.add_parser("write")
    sub.add_parser("remove")
    sub.add_parser("restore", help="the folder argument is the closed folder, closed/<task>")
    return ap


def parse(argv: Optional[list[str]]) -> argparse.Namespace:
    """The arguments, with exactly one of a command, --open-items and --close-item (exit 2 otherwise)."""
    ap = build_parser()
    args = ap.parse_args(argv)
    if [bool(args.command), args.open_items, bool(args.close_item)].count(True) != 1:
        ap.error("give one command, --open-items or --close-item")
    return args


def run_on_task(args: argparse.Namespace) -> int:
    root = os.path.abspath(args.task)
    if args.command not in NOT_ON_TASK and not os.path.isfile(os.path.join(root, "acs.yaml")):
        print(f"ERROR: {root} has no acs.yaml; not a task folder")
        return 2
    return COMMANDS[args.command](root, args)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse(argv)
    try:
        return run_on_task(args) if args.command else run_on_home(args)
    except yamlio.YamlError as exc:
        raise SystemExit(str(exc))


if __name__ == "__main__":
    sys.exit(main())
