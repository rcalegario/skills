"""The archive of a closing task's ignored files: what it holds (`plan`), how a preview words it
(`preview_lines`) and writing it once per content (`write`). Loaded by close.py by file path as
`task_archive`; behaviour for maintainers in ../docs/close.md."""
import fnmatch
import hashlib
import os
import zipfile
from dataclasses import dataclass, field
from typing import Optional

import yaml

from lib import gitutil

CACHES = {"__pycache__", ".pytest_cache"}
COMPRESSED = {".tgz", ".gz", ".xz", ".zip", ".bz2", ".zst", ".7z"}
UNITS = ("B", "KB", "MB", "GB")
CHUNK = 1 << 20


@dataclass
class Listed:
    path: str  # relative to the task folder, with "/"
    size: int
    sha256: Optional[str] = None  # None for a dropped file, which is never read


@dataclass
class Plan:
    open_lines: list[str]
    files: list[Listed] = field(default_factory=list)  # in git's order

    def kept(self) -> list[Listed]:
        return [f for f in self.files if f.sha256]

    def dropped(self) -> list[Listed]:
        return [f for f in self.files if not f.sha256]

    def groups(self) -> dict[str, list[Listed]]:
        """The kept files by sha256, in order of first appearance."""
        out: dict[str, list[Listed]] = {}
        for f in self.kept():
            out.setdefault(f.sha256, []).append(f)
        return out


def human(size: int) -> str:
    value = float(size)
    for unit in UNITS[:-1]:
        if value < 1024:
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} {UNITS[-1]}"


def sha256_of(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ignored(root: str) -> list[str]:
    """The paths git ignores under the task folder, relative to it; a nested repository ends in "/"."""
    code, out = gitutil.git(root, "ls-files", "--others", "--ignored", "--exclude-standard", "-z")
    if code != 0:
        raise SystemExit(f"ERROR: git ls-files failed in {root}")
    return [p for p in out.split("\0") if p]


def plan(root: str, repos: list[dict], excludes: list[str]) -> Plan:
    """What an archive of the task's ignored files holds; only its open lines when something stops it.
    `repos` are the README's repos: one with a worktree stops it, as a nested repository does."""
    paths = ignored(root)
    open_lines = [f"{r.get('name')}: worktree {r.get('worktree')} remains" for r in repos if r.get("worktree")]
    open_lines += [f"{p} is a nested repository" for p in paths if p.endswith("/")]
    if open_lines:
        return Plan(open_lines)
    files = []
    for rel in paths:
        if CACHES & set(rel.split("/")[:-1]):
            continue
        full = os.path.join(root, rel)
        dropped = any(fnmatch.fnmatch(rel, glob) for glob in excludes)
        files.append(Listed(rel, os.path.getsize(full), None if dropped else sha256_of(full)))
    return Plan([], files)


def preview_lines(p: Plan) -> list[str]:
    if not p.files:
        return ["close preview: no ignored files"]
    lines = [f"close preview: {len(p.files)} files, {human(sum(f.size for f in p.files))}"]
    lines += [f"  {f.path}  {human(f.size)}" for f in p.kept()]
    groups = p.groups()
    for members in groups.values():
        if len(members) > 1:
            lines.append(f"duplicates {human(members[0].size)} x{len(members)}:")
            lines += [f"  {f.path}" for f in members]
    if p.dropped():
        lines.append("dropped:")
        lines += [f"  {f.path}  {human(f.size)}" for f in p.dropped()]
    archived = sum(m[0].size for m in groups.values())
    saved = sum(m[0].size * (len(m) - 1) for m in groups.values())
    lines.append(f"archive: {len(groups)} entries, {human(archived)}; saved by dedup: {human(saved)}")
    return lines


def closed_folder(root: str) -> str:
    """The task folder's sibling closed/<task>/."""
    return os.path.join(os.path.dirname(root), "closed", os.path.basename(root))


def suffix(path: str) -> str:
    return os.path.splitext(path)[1].lower()


def write_zip(root: str, groups: dict[str, list[Listed]], target: str) -> dict[str, str]:
    """Write one entry per content to `target` through `<target>.part`; return each sha256's entry name."""
    part = target + ".part"
    entries = {}
    with zipfile.ZipFile(part, "w") as zf:
        for sha, members in groups.items():
            first = members[0]
            entries[sha] = sha + suffix(first.path)
            stored = suffix(first.path) in COMPRESSED
            zf.write(os.path.join(root, first.path), entries[sha],
                     compress_type=zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED)
    os.replace(part, target)
    return entries


def manifest_row(f: Listed, entries: dict[str, str]) -> dict:
    if not f.sha256:
        return {"path": f.path, "size": f.size, "dropped": True}
    return {"path": f.path, "entry": entries[f.sha256], "sha256": f.sha256, "size": f.size}


def write(root: str, p: Plan, closed: str) -> list[str]:
    """Write closed/files.zip and closed/manifest.yaml; return their paths. The caller refuses an existing zip."""
    os.makedirs(closed, exist_ok=True)
    target = os.path.join(closed, "files.zip")
    entries = write_zip(root, p.groups(), target)
    manifest = {"task": os.path.basename(root), "files": [manifest_row(f, entries) for f in p.files]}
    manifest_path = os.path.join(closed, "manifest.yaml")
    with open(manifest_path, "w", encoding="utf-8", newline="\n") as f:
        yaml.safe_dump(manifest, f, sort_keys=False, allow_unicode=True)
    return [target, manifest_path]
