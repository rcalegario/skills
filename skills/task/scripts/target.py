"""The task a /task target names, and what inside it the target points at (its focus).

status.py and task.py resolve their first argument here; close.py takes the home from here. The forms and the
focus table are in ../docs/target.md. Loaded by file path as task_target."""
import glob
import os
import re
import sys
from typing import NamedTuple, Optional

HERE = os.path.dirname(os.path.realpath(__file__))
CONFIG = os.path.join(HERE, "..", "config.yaml")  # the skill's config, holding `home`
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))

from lib import text  # noqa: E402
from lib import yamlio  # noqa: E402

MARKER = "acs.yaml"
AHA_ID_SHAPE = r"[A-Za-z][A-Za-z0-9]*-(\d+(?:-\d+)?)"  # group: the numbers
AHA_URL = re.compile(r"^https?://\S+/(%s)/?(?:[?#]\S*)?$" % AHA_ID_SHAPE)
SLUG = re.compile(r"^[\w.-]+$")
AHA_ID = re.compile(r"^%s$" % AHA_ID_SHAPE)
STAMP = re.compile(r"^\d{4}-\d\d-\d\d-\d{4}-(.+)$")
ITEM_FILES = {"decisions": ("decision", r"D-\d+"), "validations": ("validation", r"V-\d+")}


class Focus(NamedTuple):
    kind: str
    id: Optional[str]


class Resolved(NamedTuple):
    folder: str
    focus: Optional[Focus]
    shown: bool  # the target was not the folder itself, so the report names the folder


class Unresolved(Exception):
    """The target names no single task; its lines are what to print, with exit 2."""


def not_a_task(kind: str, what: str) -> Unresolved:
    return Unresolved(["Target: not a task - %s %s" % (kind, what)])


def not_a_task_path(path: str, home: Optional[str]) -> Unresolved:
    path = os.path.abspath(path)
    shown = from_home(path, home) if home else path
    return not_a_task("folder" if os.path.isdir(path) else "file", shown.replace("\\", "/"))


def home_dir(given: Optional[str] = None) -> Optional[str]:
    """given when set, else `home` of config.yaml with ~ expanded; None without either."""
    if given:
        return os.path.abspath(given)
    home = (yamlio.load(CONFIG, {}) or {}).get("home") if os.path.isfile(CONFIG) else None
    return os.path.abspath(os.path.expanduser(str(home))) if home else None


def resolve(target: Optional[str], home: Optional[str] = None) -> Resolved:
    """The task folder and focus `target` names; None is the current folder. Raises Unresolved."""
    home = home or home_dir()
    path = target or "."
    if path.startswith("@") and home:
        path = os.path.join(home, path[1:])
    if not os.path.exists(path):
        url = AHA_URL.match(path)
        slug = url.group(1).lower() if url else path
        if not SLUG.match(slug):
            raise not_a_task("path", path.replace("\\", "/"))
        if not home:
            raise not_a_task("slug", slug)
        return Resolved(by_slug(slug, home, exact=bool(url)), None, True)
    start = os.path.abspath(path)
    folder = task_above(start, home)
    if not folder:
        raise not_a_task_path(start, home)
    return Resolved(folder, focus(os.path.relpath(start, folder)), start != folder)


def by_slug(slug: str, home: str, exact: bool = False) -> str:
    """The one task folder named <stamp>-<slug> under <home>/tasks/<repo>/. Raises Unresolved, saying why not."""
    slug = slug.lower()
    tasks = os.path.join(home, "tasks")
    found = slug_folders(tasks, "*", slug)
    if len(found) == 1:
        return found[0]
    if found:
        raise Unresolved(["ERROR: %s names %d tasks:" % (slug, len(found))]
                         + ["- %s" % from_home(f, home) for f in found])
    closed = slug_folders(tasks, os.path.join("*", "closed"), slug, marker=None)
    if len(closed) == 1:
        shown = from_home(closed[0], home)
        raise Unresolved(["Closed: %s - restore with close.py %s restore" % (shown, shown)])
    meant = suggestions(slug, tasks, exact)
    if meant:
        raise Unresolved(["Did you mean %s?" % " or ".join(filter(None, [", ".join(meant[:-1]), meant[-1]]))])
    raise not_a_task("Aha record", slug.upper()) if aha_numbers(slug) else not_a_task("slug", slug)


def suggestions(slug: str, tasks: str, exact: bool) -> list[str]:
    """The open slugs a mistyped one may mean: none when exact, for an Aha id only those with its numbers."""
    if exact:
        return []
    numbers = aha_numbers(slug)
    return [s for s in near_misses(slug, task_slugs(tasks)) if not numbers or aha_numbers(s) == numbers]


def aha_numbers(slug: str) -> Optional[str]:
    """The numbers of an Aha-shaped slug (`85-9` of `ahsmt-85-9`), None for any other slug."""
    m = AHA_ID.match(slug)
    return m.group(1) if m else None


def slug_folders(tasks: str, parent: str, slug: str, marker: Optional[str] = MARKER) -> list[str]:
    """The folders <tasks>/<parent>/<stamp>-<slug>, holding the marker when one is given, sorted."""
    named = re.compile(r"^\d{4}-\d\d-\d\d-\d{4}-%s$" % re.escape(slug), re.I)
    return sorted(f for f in glob.glob(os.path.join(glob.escape(tasks), parent, "*-" + glob.escape(slug)))
                  if named.match(os.path.basename(f)) and os.path.isdir(f)
                  and (marker is None or os.path.isfile(os.path.join(f, marker))))


def task_slugs(tasks: str) -> list[str]:
    """The slug of every task folder <tasks>/<repo>/<stamp>-<slug> holding the marker."""
    names = (os.path.basename(f) for f in glob.glob(os.path.join(glob.escape(tasks), "*", "*"))
             if os.path.isfile(os.path.join(f, MARKER)))
    return sorted({m.group(1).lower() for m in map(STAMP.match, names) if m})


def near_misses(slug: str, slugs: list[str]) -> list[str]:
    """The slugs a mistyped one may mean, closest first: an edit distance of at most 2, one word changed,
    or the only slug it begins."""
    words = slug.split("-")

    def one_word(other):
        theirs = other.split("-")
        return len(theirs) == len(words) and sum(a != b for a, b in zip(words, theirs)) == 1

    near = {s for s in slugs if text.distance(slug, s) <= 2 or one_word(s)}
    begun = [s for s in slugs if s.startswith(slug)]
    near |= set(begun) if len(begun) == 1 else set()
    return sorted(near, key=lambda s: (text.distance(slug, s), s))


def from_home(path: str, home: str) -> str:
    """path from the home with "/" when it lies inside the home, else as given."""
    if os.path.normcase(path).startswith(os.path.normcase(home) + os.sep):
        return os.path.relpath(path, home).replace("\\", "/")
    return path


def task_above(path: str, home: Optional[str]) -> Optional[str]:
    """The nearest folder from path upward that holds the marker, stopping at the home or the drive root."""
    here = path if os.path.isdir(path) else os.path.dirname(path)
    stop = os.path.normcase(home) if home else None
    while True:
        if os.path.isfile(os.path.join(here, MARKER)):
            return here
        parent = os.path.dirname(here)
        if parent == here or os.path.normcase(here) == stop:
            return None
        here = parent


def focus(rel: str) -> Optional[Focus]:
    """What a path relative to the task folder points at, by the table of docs/target.md."""
    parts = [p for p in rel.replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts:
        return None
    if parts[:2] == [".specs", "features"] and len(parts) > 2:
        return Focus("feature", parts[2])
    if parts == [".specs", "roadmap.yaml"]:
        return Focus("roadmap", None)
    if parts == ["pending.yaml"]:
        return Focus("pending", None)
    if parts == ["follow-ups.yaml"]:
        return Focus("follow-ups", None)
    if parts[0] == "repos" and len(parts) > 1:
        return Focus("repo", parts[1])
    if parts[0] in ITEM_FILES and len(parts) > 1:
        kind, pattern = ITEM_FILES[parts[0]]
        m = re.match(pattern + r"(?=-|\.|$)", parts[1])
        if m:
            return Focus(kind, m.group(0))
    return Focus("file", "/".join(parts))


def with_focus(resolved: Resolved, kind: str, ident: str) -> Resolved:
    """resolved with that focus when the target set none, so the report shows it."""
    return resolved if resolved.focus else resolved._replace(focus=Focus(kind, ident), shown=True)


def lines(resolved: Resolved, home: Optional[str] = None) -> list[str]:
    """The Task and Focus lines that follow the Step line; none when the target was the folder itself."""
    if not resolved.shown:
        return []
    home = home or home_dir()
    out = ["Task: %s" % (from_home(resolved.folder, home) if home else resolved.folder)]
    if resolved.focus:
        out.append("Focus: " + " ".join(v for v in resolved.focus if v))
    return out
