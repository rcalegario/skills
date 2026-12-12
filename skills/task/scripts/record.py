"""record.py - what task.py does around a command's edit: the --note journal note and the --commit of the task folder.

Loaded by task.py and closing.py by its file path as `task_record` (see the skill's CLAUDE.md).
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))

from lib import gitutil  # noqa: E402
from lib import modules  # noqa: E402
from lib import yamlio  # noqa: E402

commands = modules.load(os.path.join(HERE, "commands.py"), "task_commands")  # cmd_journal, find_file, Refusal

# The journal type of each command's --note; any other command writes `note`.
NOTE_TYPES = {"decide": "decision", "supersede": "decision", "drop": "decision", "new decision": "decision",
              "validate": "validation", "consolidate": "consolidate", "merged": "merge"}


def slug(name):
    return re.sub(r"^\d{4}-\d{2}-\d{2}-\d{4}-", "", name)


def command_name(a):
    return "new %s" % a.kind if a.command == "new" else a.command


def note_type(root, a):
    """--note-type, else the command's type, a spike's run being `spike`."""
    if a.note_type:
        return a.note_type
    command = command_name(a)
    if command == "validate" and yamlio.load(commands.find_file(root, "validations", a.id), {}).get("decides"):
        return "spike"
    return NOTE_TYPES.get(command, "note")


def note(root, a):
    """Write the command's --note as a journal note; the line it prints, or None without one."""
    if not a.note:
        return None
    return commands.cmd_journal(root, argparse.Namespace(type=note_type(root, a), text=a.note, refs=a.note_refs))


def commit_title(root, a, printed):
    """docs(<slug>): the command and the ids its printed lines name; a journal note's own text for `journal`."""
    if a.command == "journal":
        what = a.text if len(a.text) <= 60 else a.text[:57].rstrip() + "..."
    else:
        what = " ".join([command_name(a)] + list(dict.fromkeys(re.findall(r"\b(?:[DVPJ]|FU)-\d+\b", " ".join(printed)))))
    return "docs(%s): %s" % (slug(os.path.basename(root)), what)


def commit(root, a, printed):
    """Commit the task folder alone in its home repository; other staged paths stay staged."""
    title = a.message or commit_title(root, a, printed)
    git(root, "add", "-A", "--", ".")
    if gitutil.git(root, "diff", "--cached", "--quiet", "--", ".")[0] == 0:
        return "nothing to commit"
    git(root, "commit", "-q", "-m", title, "--", ".")
    return "committed %s %s" % (gitutil.head_sha(root), title)


def git(root, *args):
    """Run a git step of the commit; on a failure, say that the edit is saved and how to finish the commit."""
    code, out = gitutil.git(root, *args)
    if code != 0:
        raise commands.Refusal(
            "git %s exited %d in %s%s. The changes are saved, only the commit is missing: see why with "
            "`git -C %s status`, fix it, then run `task.py %s sync --commit`"
            % (args[0], code, root, ": " + out if out else "", root, root))
