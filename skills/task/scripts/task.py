#!/usr/bin/env python3
"""task.py - writes the YAML files of a /task folder, so no id, date or status is typed by hand.

Usage:
    python task.py [target] journal --type T --text TEXT [--refs D-01,V-02]
    python task.py [target] judge --stop CATEGORY --target T (--answer TEXT | --answer-file PATH)
    python task.py [target] answer JV-nnn (--agree | --disagree --why TEXT)
    python task.py [target] autonomy [--stop CATEGORY (--mode shadow|auto | --model opus|sonnet|haiku)]
    python task.py [target] new decision SLUG --title T --question Q [--born-from D-01] [--requirement AC-1.1,AC-2.1] [--discuss-with me]
    python task.py [target] new validation SLUG --title T --how H --expected E [--where W] [--requirement AC-1.1,AC-2.1 | --decides D-01]
    python task.py [target] new pending --with WHO --action A [--refs D-01]
    python task.py [target] new follow-up --text TEXT [--refs D-01]
    python task.py [target] decide D-nn --decision TEXT --why TEXT [--proposed] [--pr-note TEXT]
    python task.py [target] supersede D-old D-new
    python task.py [target] drop D-nn --why TEXT
    python task.py [target] validate V-nn --status passed|failed|dropped [--evidence TEXT] [--attach FILE]
    python task.py [target] close P-n|FU-n [--status done|dropped] [--link URL]
    python task.py [target] defer P-n
    python task.py [target] consolidate
    python task.py [target] merged
    python task.py [target] abandon --why TEXT
    python task.py [target] sync

Every command but `journal` also takes --note TEXT [--note-type T] [--note-refs D-01], which writes a journal
note after its edit, typed after the command unless --note-type says otherwise. Every command also takes --commit [--message M],
which commits the task folder alone in its home once the check passes, titled `docs(<slug>): <command> <ids>`
(a journal note's own text for `journal`) unless --message gives the title.

`sync` writes the status of every requirement and item (acs.yaml) and of every roadmap feature and milestone
(.specs/roadmap.yaml) from the rest of the folder, and the generated blocks of brief.md: the requirements
(BRIEF-2) from acs.yaml and the open items (BRIEF-4) from the decisions and pending.yaml; every other command
does it after its own edit. None of these is typed by hand.

Each command edits only the lines it owns (comments and order stay), then runs the status.py checks and
exits 1 when the folder has failures. The target resolves as status.py's (../docs/target.md); one that names
no single task writes nothing and exits 2. The folder layout is in ../reference/format.md.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))

import status  # noqa: E402  (by name: task.py runs only as a script, whose folder Python puts on sys.path)
from lib import modules  # noqa: E402
from lib import yamledit as ye  # noqa: E402
from lib import yamlio  # noqa: E402

# Loaded by file path, never through sys.path (see the skill's CLAUDE.md).
commands = modules.load(os.path.join(HERE, "commands.py"), "task_commands")  # each command's edit
task_sync = modules.load(os.path.join(HERE, "sync.py"), "task_sync")  # acs, brief and roadmap from one load
record = modules.load(os.path.join(HERE, "record.py"), "task_record")  # --note and --commit
target = modules.load(os.path.join(HERE, "target.py"), "task_target")  # the task a target names


def cmd_sync(loaded):
    """Sync the loaded task (sync.py)."""
    return "sync: %d acs.yaml line(s) changed" % task_sync.sync(loaded)


def cmd_consolidate(root, a):
    """consolidate with status.py's sources digest, looked up at each call (the tests patch it there)."""
    return commands.cmd_consolidate(root, a, status.sources_digest)


def cmd_merged(root, a):
    """merged with the features of a load of the task before the edit."""
    return commands.cmd_merged(root, a, lambda r: status.Task(r).features)


def cmd_drop(root, a):
    """drop with derive.py's active children, from a load of the task before the edit."""
    return commands.cmd_drop(root, a, lambda r: status.Task(r).derived.children())


def cmd_new(root, a):
    return {"decision": commands.cmd_new_decision, "validation": commands.cmd_new_validation,
            "pending": commands.cmd_new_pending, "follow-up": commands.cmd_new_follow_up}[a.kind](root, a)


# The edit each command makes before the load, the sync and the check.
EDITS = {
    "journal": commands.cmd_journal,
    "judge": commands.cmd_judge,
    "answer": commands.cmd_answer,
    "autonomy": commands.cmd_autonomy,
    "new": cmd_new,
    "decide": commands.cmd_decide,
    "supersede": commands.cmd_supersede,
    "drop": cmd_drop,
    "validate": commands.cmd_validate,
    "close": commands.cmd_close,
    "defer": commands.cmd_defer,
    "consolidate": cmd_consolidate,
    "merged": cmd_merged,
    "abandon": commands.cmd_abandon,
}


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("task", nargs="?", default=".")
    sub = ap.add_subparsers(dest="command")
    sub.required = True
    note = argparse.ArgumentParser(add_help=False)
    note.add_argument("--note", help="also write this journal note")
    note.add_argument("--note-type", choices=commands.JOURNAL_TYPES, help="the note's type when not the command's")
    note.add_argument("--note-refs")
    commit = argparse.ArgumentParser(add_help=False)
    commit.add_argument("--commit", action="store_true", help="commit the task folder in its home once the check passes")
    commit.add_argument("--message", help="the commit title when not the generated one")

    def add(name, parent=sub, shared=(commit, note), **kw):
        return parent.add_parser(name, parents=list(shared), **kw)

    j = add("journal", shared=(commit,))
    j.set_defaults(note=None)
    j.add_argument("--type", required=True, choices=commands.JOURNAL_TYPES)
    j.add_argument("--text", required=True)
    j.add_argument("--refs")

    jg = add("judge")
    jg.add_argument("--stop", required=True, choices=commands.verdict.STOPS, help="the stop's category in the rubric")
    jg.add_argument("--target", required=True, help="what the stop is about: a feature, a PR, the task")
    reply = jg.add_mutually_exclusive_group(required=True)
    reply.add_argument("--answer", help="the judge's reply; its last `judge:` block is recorded")
    reply.add_argument("--answer-file", help="a file holding the judge's reply, so no shell reads its text")

    an = add("answer")
    an.add_argument("id", help="the JV-nnn the owner answered")
    side = an.add_mutually_exclusive_group(required=True)
    side.add_argument("--agree", action="store_true")
    side.add_argument("--disagree", action="store_true")
    an.add_argument("--why", help="the owner's reason for a disagreement, in one line")

    au = add("autonomy")
    au.add_argument("--stop", help="the category to change")
    au.add_argument("--mode", help="shadow: the owner still answers; auto: the judge answers alone")
    au.add_argument("--model", help="the model the judge runs on for this category")

    new = add("new", shared=()).add_subparsers(dest="kind")
    new.required = True
    d = add("decision", new)
    d.add_argument("slug")
    d.add_argument("--title", required=True)
    d.add_argument("--question", required=True)
    d.add_argument("--born-from")
    d.add_argument("--requirement", help="AC-n.m list whose root decision this becomes")
    d.add_argument("--discuss-with")
    v = add("validation", new)
    v.add_argument("slug")
    v.add_argument("--title", required=True)
    v.add_argument("--how", required=True)
    v.add_argument("--expected", required=True)
    v.add_argument("--where", default="clone")
    v.add_argument("--requirement", help="AC-n.m list this validation proves")
    v.add_argument("--decides", help="makes it a spike that settles these decisions")
    p = add("pending", new)
    p.add_argument("--with", dest="who", required=True)
    p.add_argument("--action", required=True)
    p.add_argument("--refs")

    fu = add("follow-up", new)
    fu.add_argument("--text", required=True, help="an improvement for later, beyond what the task needs")
    fu.add_argument("--refs")

    de = add("decide")
    de.add_argument("id")
    de.add_argument("--decision", required=True)
    de.add_argument("--why")
    de.add_argument("--proposed", action="store_true")
    de.add_argument("--pr-note")
    su = add("supersede")
    su.add_argument("old")
    su.add_argument("new")
    dr = add("drop")
    dr.add_argument("id")
    dr.add_argument("--why", required=True, help="why the question no longer exists")
    va = add("validate")
    va.add_argument("id")
    va.add_argument("--status", required=True, choices=("passed", "failed", "dropped"))
    va.add_argument("--evidence")
    va.add_argument("--attach", action="append", help="file name under validations/evidence/")
    cl = add("close")
    cl.add_argument("id")
    cl.add_argument("--status", default="done", choices=("done", "dropped"))
    cl.add_argument("--link")
    df = add("defer")
    df.add_argument("id", help="the open P-n that is an improvement for later, not something the task lacks")
    add("consolidate")
    add("merged")
    ab = add("abandon")
    ab.add_argument("--why", required=True, help="why the task stops here")
    add("sync")
    return ap


def main(argv=None):
    try:
        return run(argv)
    except yamlio.YamlError as exc:
        raise SystemExit(str(exc))


def run(argv):
    args = build_parser().parse_args(argv)
    try:
        root = target.resolve(args.task).folder
    except target.Unresolved as exc:
        print("\n".join(exc.args[0]))
        return 2
    # The command edits its own file; then the task is loaded once, synced from that load, and the
    # check runs over the same load, which holds what sync wrote. `sync` has no edit of its own.
    try:
        printed = []
        if args.command != "sync":
            printed.append(EDITS[args.command](root, args))
        noted = record.note(root, args)
        if noted:
            printed.append(noted)
    except (commands.Refusal, ye.EditError) as exc:
        print("ERROR: %s" % exc)
        return 1
    for line in printed:
        print(line)
    loaded = status.Task(root)
    synced = cmd_sync(loaded)
    if args.command == "sync":
        print(synced)
    check = status.Task(root, loaded.model)
    check.check()
    for failure in check.failures:
        print("FAIL: %s" % failure)
    if check.failures:
        return 1
    if not args.commit:
        return 0
    try:
        print(record.commit(root, args, printed))
    except commands.Refusal as exc:
        print("ERROR: %s" % exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
