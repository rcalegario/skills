"""The closing record of a task with its open items (`write`), taking its folder out of the home
(`remove`) and bringing it back (`restore`). Loaded by close.py by file path as `task_closing`;
behaviour for maintainers in ../docs/close.md."""
import argparse
import datetime
import glob
import hashlib
import os
import posixpath
import re
import shutil
import zipfile
from typing import Optional, Protocol

import yaml

from lib import gitutil
from lib import modules
from lib import yamlio

HERE = os.path.dirname(os.path.realpath(__file__))
archive = modules.load(os.path.join(HERE, "archive.py"), "task_archive")
commands = modules.load(os.path.join(HERE, "commands.py"), "task_commands")  # cmd_close, shared with task.py close
task_record = modules.load(os.path.join(HERE, "record.py"), "task_record")  # slug, shared with task.py --commit

TIMELINE_TYPES = commands.TIMELINE_TYPES
# task.py journal now takes only a closed set of types; older tasks wrote these names for the same events.
TYPE_ALIASES = {"created": "start", "decided": "decision", "decide": "decision", "consolidated": "consolidate",
                "planned": "plan", "built": "build", "validated": "validation", "validate": "validation",
                "validation-run": "validation", "reviewed": "review"}
TODO = "TODO"
MAX_SENTENCE = 120
REF_RE = re.compile(r"\b(?:[DVPJ]-\d+|AC-\d+(?:\.\d+)*)\b")
ARCHIVE_FILES = ("manifest.yaml", "files.zip")
RESTORE_RE = re.compile(r"^- \*\*restore:\*\* ([0-9a-f]{4,40})$")


class TaskView(Protocol):
    """What write reads of a loaded task (status.Task)."""
    root: str
    journal: list
    pending: list
    features: dict

    def readme(self) -> dict: ...

    def repos(self) -> list[dict]: ...


class Refused(Exception):
    """Something stops the command; `reasons` holds one line each, and nothing was written."""

    def __init__(self, reasons: list[str]):
        super().__init__("; ".join(reasons))
        self.reasons = reasons


def uncommitted(path: str) -> list[str]:
    """The paths git reports changed or untracked under `path` (ignored files left out)."""
    code, out = gitutil.git(path, "status", "--porcelain", "-uall", "--", ".")
    if code != 0:
        raise Refused([f"git status failed in {path}"])
    # gitutil strips the output, so the first line may have lost the blank of its two-letter status
    return [line[2:].lstrip() for line in out.splitlines() if line]


def first_sentence(text: object) -> str:
    """The text up to its first ". ", on one line, cut at MAX_SENTENCE characters with "..."."""
    text = " ".join(str(text).split())
    end = text.find(". ")
    if end >= 0:
        text = text[:end + 1]
    if len(text) > MAX_SENTENCE:
        text = text[:MAX_SENTENCE].rstrip() + "..."
    return text


def header(task: TaskView, today: datetime.date, restore: str) -> list[str]:
    readme = task.readme()
    ident = str(readme.get("id") or os.path.basename(task.root))
    repos = ", ".join(f"{r.get('name')} ({r.get('branch') or 'no branch'} -> {r.get('target') or 'main'})"
                      for r in task.repos())
    prs = dict.fromkeys(str(feat["pr"]) for _, feat in sorted(task.features.items()) if feat.get("pr"))
    start = datetime.date.fromisoformat(ident[:10])
    sessions = dict.fromkeys(str(n["session"]) for n in task.journal if isinstance(n, dict) and n.get("session"))
    return [
        f"# {ident} {readme.get('title') or ''}".rstrip(),
        "",
        f"- **link:** {readme.get('link') or 'none'}",
        f"- **repos:** {repos or 'none'}",
        f"- **PRs:** {', '.join(prs) or 'none'}",
        *([f"- **abandoned:** {readme['abandoned']} · {first_sentence(readme.get('abandoned_why') or '')}"]
          if readme.get("abandoned") else []),
        f"- **start:** {start} · **end:** {today} · **duration:** {(today - start).days} days",
        f"- **sessions:** {', '.join(sessions) or 'none'}",
        f"- **restore:** {restore}",
    ]


def timeline(task: TaskView) -> list[str]:
    """One "### <date>" per day, in date order: the notes of TIMELINE_TYPES (an older name through
    TYPE_ALIASES, shown by its canonical one), then each repo's merge."""
    days: dict[str, list[str]] = {}
    for note in task.journal:
        if not isinstance(note, dict):
            continue
        kind = TYPE_ALIASES.get(note.get("type"), note.get("type"))
        if kind in TIMELINE_TYPES:
            days.setdefault(str(note.get("date")), []).append(
                f"- {note.get('id')} {kind}: {first_sentence(note.get('text', ''))}")
    for repo in task.repos():
        if repo.get("merged"):
            days.setdefault(str(repo["merged"]), []).append(
                f"- merge: {repo.get('name')} merged into {repo.get('target') or 'main'}")
    out = []
    for day in sorted(days):
        out += [f"### {day}", ""] + days[day] + [""]
    return out


def closed_relpath(root: str) -> str:
    """The closed folder's path from the home's root, with "/"."""
    code, prefix = gitutil.git(root, "rev-parse", "--show-prefix")
    if code != 0:
        raise Refused([f"{root} is not in a git repository"])
    task = prefix.rstrip("/")
    return posixpath.join(posixpath.dirname(task), "closed", posixpath.basename(task))


def record(task: TaskView, today: datetime.date, restore: str, closed_rel: str) -> str:
    lines = header(task, today, restore)
    lines += ["", "## Summary", "", TODO, "", "## Timeline", ""] + timeline(task)
    lines += ["## Lessons", "", TODO, "", "## Restore", "",
              f"    python3 <skill-dir>/scripts/close.py {closed_rel} restore", ""]
    return "\n".join(lines)


def open_pending(task: TaskView) -> list[dict]:
    return [p for p in task.pending if isinstance(p, dict) and p.get("status") == "open"]


def follow_up_rows(texts: list[str]) -> list[dict]:
    rows = []
    for n, text in enumerate(texts, 1):
        refs = list(dict.fromkeys(REF_RE.findall(text)))
        rows.append({"id": f"FU-{n}", "text": text, "refs": refs, "status": "open", "closed": None})
    return rows


def dump(path: str, data: object) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True, default_flow_style=None, width=1000)


def missing(closed: str, names: tuple[str, ...]) -> list[str]:
    """The paths of `names` the closed folder lacks."""
    return [os.path.join(closed, n) for n in names if not os.path.isfile(os.path.join(closed, n))]


def write(task: TaskView, follow_ups: list[str]) -> list[str]:
    """Write closed.md, pending.yaml (the open P-n), follow-ups.yaml and a copy of judge.yaml, when there is
    one, into the task's closed folder; return the paths written. Raises Refused."""
    root = task.root
    closed = archive.closed_folder(root)
    reasons = [f"{p} is not committed" for p in uncommitted(root)]
    reasons += [f"{p} is missing; run archive first" for p in missing(closed, ARCHIVE_FILES)]
    target = os.path.join(closed, "closed.md")
    if os.path.exists(target):
        reasons.append(f"{target} exists")
    if reasons:
        raise Refused(reasons)
    text = record(task, datetime.date.today(), gitutil.head_sha(root), closed_relpath(root))
    with open(target, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    pending, later = os.path.join(closed, "pending.yaml"), os.path.join(closed, "follow-ups.yaml")
    dump(pending, open_pending(task))
    dump(later, follow_up_rows(follow_ups))
    written = [target, pending, later]
    verdicts = os.path.join(root, "judge.yaml")
    if os.path.isfile(verdicts):
        written.append(shutil.copyfile(verdicts, os.path.join(closed, "judge.yaml")))
    return written


def kept_rows(closed: str) -> list[dict]:
    """The manifest rows of the files the archive kept (dropped ones left out)."""
    manifest = yamlio.load(os.path.join(closed, "manifest.yaml"), {})
    return [row for row in manifest.get("files") or [] if not row.get("dropped")]


def zip_problems(closed: str) -> list[str]:
    """One line per kept manifest entry that files.zip lacks or holds with another sha256."""
    out = []
    try:
        zf = zipfile.ZipFile(os.path.join(closed, "files.zip"))
    except zipfile.BadZipFile:
        return ["files.zip: not a zip file"]
    with zf:
        names = set(zf.namelist())
        checked = set()
        for row in kept_rows(closed):
            entry = row.get("entry")
            if entry in checked:
                continue
            checked.add(entry)
            if entry not in names:
                out.append(f"files.zip: {entry} missing")
                continue
            digest = hashlib.sha256()
            with zf.open(entry) as f:
                for chunk in iter(lambda: f.read(archive.CHUNK), b""):
                    digest.update(chunk)
            if digest.hexdigest() != row.get("sha256"):
                out.append(f"files.zip: {entry} sha256 mismatch")
    return out


def has_todo(path: str) -> bool:
    with open(path, encoding="utf-8") as f:
        return any(line.strip() == TODO for line in f)


def changed_since_restore(record_path: str, parent: str, name: str) -> list[str]:
    """[] when the task folder at HEAD is the one closed.md's restore: commit holds, so restore brings it all back."""
    sha = restore_sha(record_path)
    if not sha:
        return [f"{record_path} has no restore: line"]
    code, _ = gitutil.git(parent, "diff", "--quiet", sha, "HEAD", "--", name)
    if code == 0:
        return []
    if code == 1:
        return [f"{os.path.join(parent, name)} changed since the restore commit {sha}, which restore would bring back"]
    return [f"git diff {sha} HEAD failed in {parent}"]


def remove(root: str) -> list[str]:
    """Take the task folder out of the home in one commit, once its closed folder is committed and whole."""
    closed = archive.closed_folder(root)
    record_path = os.path.join(closed, "closed.md")
    absent = missing(closed, ("closed.md",) + ARCHIVE_FILES)
    if absent:
        raise Refused([f"{absent[0]} is missing; run archive and write first"])
    reasons = []
    if has_todo(record_path):
        reasons.append(f"{record_path} still has a TODO line; fill Summary and Lessons and commit")
    reasons += [f"{p} is not committed" for p in uncommitted(closed) if posixpath.basename(p) != "files.zip"]
    reasons += [f"{p} is not committed" for p in uncommitted(root)]
    parent, name = os.path.split(root)
    reasons += changed_since_restore(record_path, parent, name)
    reasons += zip_problems(closed)
    if reasons:
        raise Refused(reasons)
    for args in (("rm", "-r", "-q", "--", name),
                 ("commit", "-q", "-m", f"docs({task_record.slug(name)}): remove the closed task folder", "--", name)):
        code, out = gitutil.git(parent, *args)
        if code != 0:
            raise Refused([f"git {args[0]} failed in {parent}: {out}"])
    shutil.rmtree(root, ignore_errors=True)  # the ignored files git rm leaves
    return [f"removed {root} in {gitutil.head_sha(parent)}"]


def restore_sha(record_path: str) -> Optional[str]:
    """The sha of closed.md's "- **restore:** <sha>" line; None without one."""
    with open(record_path, encoding="utf-8") as f:
        for line in f:
            m = RESTORE_RE.match(line.strip())
            if m:
                return m.group(1)
    return None


ITEM_FILE = {"P": "pending.yaml", "FU": "follow-ups.yaml"}  # the file each item kind of a closed task lives in
ITEM_FILES = tuple(ITEM_FILE.values())
ITEM_ID_RE = re.compile(r"(P|FU)-\d+")


def item_line(item: dict) -> str:
    """`P-n <action> (with: a, b)` for a pending item, `FU-n <text>` for a follow-up."""
    if "action" in item:
        who = ", ".join(str(w) for w in item.get("with") or [])
        return f"{item.get('id')} {item.get('action')}" + (f" (with: {who})" if who else "")
    return f"{item.get('id')} {item.get('text')}"


def open_of(closed: str) -> list[dict]:
    """The items with status open in a closed folder's pending.yaml, then its follow-ups.yaml."""
    out = []
    for name in ITEM_FILES:
        rows = yamlio.as_list(yamlio.load(os.path.join(closed, name), []))
        out += [r for r in rows if isinstance(r, dict) and r.get("status") == "open"]
    return out


def open_items(home: str) -> list[str]:
    """The open items of every <home>/tasks/<repo>/closed/<task>/, under a repo line and an indented task line,
    in name order; repos and tasks with none left out."""
    out = []
    tasks_dir = os.path.join(home, "tasks")
    for repo in sorted(os.listdir(tasks_dir)) if os.path.isdir(tasks_dir) else []:
        closed_root = os.path.join(tasks_dir, repo, "closed")
        if not os.path.isdir(closed_root):
            continue
        lines = []
        for task in sorted(os.listdir(closed_root)):
            items = open_of(os.path.join(closed_root, task))
            if items:
                lines += [f"  {task}"] + [f"    {item_line(i)}" for i in items]
        if lines:
            out += [repo] + lines
    return out or ["open items: none"]


def closed_match(home: str, task: str) -> str:
    """The one <home>/tasks/*/closed/ folder named `task` or ending in -<task>. Raises Refused."""
    pattern = os.path.join(glob.escape(home), "tasks", "*", "closed", "*")
    hits = sorted(p for p in glob.glob(pattern)
                  if os.path.isdir(p) and (os.path.basename(p) == task or os.path.basename(p).endswith("-" + task)))
    if not hits:
        raise Refused([f"no closed task matches {task}"])
    if len(hits) > 1:
        raise Refused([f"{task} matches more than one closed task: {', '.join(hits)}"])
    return hits[0]


def close_item(home: str, task: str, ident: str, status: str) -> list[str]:
    """Write `status` and today's date on item `ident` in the closed task's pending.yaml (P-n) or
    follow-ups.yaml (FU-n), with the edit task.py close uses. Raises Refused."""
    m = ITEM_ID_RE.fullmatch(ident)
    if not m:
        raise Refused([f"{ident} is neither a P-n nor an FU-n"])
    closed = closed_match(home, task)
    try:
        args = argparse.Namespace(id=ident, status=status, link=None)
        return [commands.cmd_close(closed, args, ITEM_FILE[m.group(1)])]
    except commands.Refusal as exc:
        raise Refused([str(exc)]) from exc


def restore(closed: str) -> list[str]:
    """Bring the task folder back: its tracked files from the restore commit, its ignored files from files.zip.
    Commits nothing and leaves the closed folder in place."""
    closed = os.path.abspath(closed)
    task = os.path.join(os.path.dirname(os.path.dirname(closed)), os.path.basename(closed))
    record_path = os.path.join(closed, "closed.md")
    sha = restore_sha(record_path) if os.path.isfile(record_path) else None
    if not sha:
        raise Refused([f"{record_path} has no restore: line"])
    if os.path.exists(task):
        raise Refused([f"{task} exists"])
    absent = missing(closed, ARCHIVE_FILES)
    if absent:
        raise Refused([f"{p} is missing" for p in absent])
    problems = zip_problems(closed)
    if problems:
        raise Refused(problems)
    parent = os.path.dirname(task)
    code, out = gitutil.git(parent, "checkout", sha, "--", os.path.basename(task))
    if code != 0:
        raise Refused([f"git checkout {sha} failed in {parent}: {out}"])
    rows = kept_rows(closed)
    with zipfile.ZipFile(os.path.join(closed, "files.zip")) as zf:
        for row in rows:
            target = os.path.join(task, *row["path"].split("/"))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with zf.open(row["entry"]) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst, archive.CHUNK)
    return [f"restored {task} from {sha}; {len(rows)} files extracted"]
