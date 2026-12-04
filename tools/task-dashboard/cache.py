"""cache.py - what the dashboard built for each task, kept while the task's files keep their signature.

A task's signature is (relative path, mtime_ns, size) of every file under its folder outside repos/: everything
the dashboard reads of a task (status.py reads no git and nothing under repos/). The same signature returns the
kept entry with no file opened; any other builds the entry again. An edit that keeps a file's mtime and size is
not seen; reset() drops everything.
"""
import dataclasses
import os
import threading
from typing import Any

_entries = {}  # normalized folder path -> Entry
_lock = threading.Lock()


@dataclasses.dataclass
class Entry:
    """One task as built for one signature: its row, status.py's Task and collect() (None for a broken task),
    and the values later requests build from them (see once)."""

    signature: tuple
    row: dict
    task: Any = None
    data: Any = None
    built: dict = dataclasses.field(default_factory=dict)

    def once(self, name, build):
        """The value `name` of this entry, built by build() the first time it is asked for. Two requests at
        once may both build it; either result is right, since both come from the same files."""
        if name not in self.built:
            self.built[name] = build()
        return self.built[name]


def newest(sig):
    """The newest mtime in a signature, in seconds, or None when it lists no file."""
    mtime = max((m for _, m, _ in sig), default=None)
    return None if mtime is None else mtime / 1e9


def key(path):
    return os.path.normcase(os.path.abspath(path))


def signature(path):
    """(relative path, mtime_ns, size) of every file of the task outside repos/, sorted."""
    top = key(path)
    out = []
    for root, dirs, files in os.walk(path):
        if key(root) == top:
            dirs[:] = [d for d in dirs if d != "repos"]
        for name in files:
            full = os.path.join(root, name)
            try:
                st = os.stat(full)
            except OSError:  # removed while walking: the next signature will not list it
                continue
            out.append((os.path.relpath(full, path), st.st_mtime_ns, st.st_size))
    out.sort()
    return tuple(out)


def entry(path, build):
    """The entry of the task at `path`: the kept one while its signature holds, else a new one from
    build(signature), which returns (row, task, data)."""
    sig = signature(path)
    with _lock:
        kept = _entries.get(key(path))
    if kept is not None and kept.signature == sig:
        return kept
    fresh = Entry(sig, *build(sig))
    with _lock:
        _entries[key(path)] = fresh
    return fresh


def prune(paths):
    """Drop the entries of folders not in `paths` (the home's current task folders)."""
    keep = {key(p) for p in paths}
    with _lock:
        for k in [k for k in _entries if k not in keep]:
            del _entries[k]


def holds(path):
    """Whether an entry is kept for the folder: for the tests, which check that a folder gone is dropped."""
    with _lock:
        return key(path) in _entries


def reset():
    """Forget every task: the next request reads each one from its files."""
    with _lock:
        _entries.clear()
