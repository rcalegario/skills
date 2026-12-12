"""retro.py - the owner's agreement with the judge, per category, from every judge.yaml of the home.

`close.py <task> retro` prints `lines()` and writes nothing. Loaded by close.py by file path as `task_retro`;
behaviour for maintainers in ../docs/close.md.
"""
import dataclasses
import glob
import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))

from lib import modules  # noqa: E402
from lib import yamlio  # noqa: E402

autonomy = modules.load(os.path.join(HERE, "autonomy.py"), "task_autonomy")
verdict = modules.load(os.path.join(HERE, "verdict.py"), "task_verdict")

NO_STOPS = "retro: no judged stops in this task"
ROW = "{:<14} {:<7} {:<10} {:<11} {:<15} {}"


@dataclasses.dataclass(frozen=True)
class Answer:
    folder: str
    entry: dict

    @property
    def agreed(self) -> bool:
        return self.entry["user_answer"] == "agree"

    @property
    def missed(self) -> bool:
        return not self.agreed and self.entry.get("verdict") in verdict.PASSING


def judge_files(root: str) -> list[str]:
    """Every judge.yaml of the home the task folder sits in; a closed copy of a task still in place left out."""
    tasks = os.path.dirname(os.path.dirname(root))
    live = sorted(glob.glob(os.path.join(glob.escape(tasks), "*", "*", "judge.yaml")))
    closed = sorted(glob.glob(os.path.join(glob.escape(tasks), "*", "closed", "*", "judge.yaml")))
    in_place = {os.path.dirname(p) for p in live}
    return live + [p for p in closed if os.path.join(tasks_of(p), folder_of(p)) not in in_place]


def folder_of(path: str) -> str:
    return os.path.basename(os.path.dirname(path))


def tasks_of(closed_path: str) -> str:
    """tasks/<repo> of a tasks/<repo>/closed/<task>/judge.yaml."""
    return os.path.dirname(os.path.dirname(os.path.dirname(closed_path)))


def answered(path: str) -> list[Answer]:
    entries = yamlio.as_list(yamlio.load(path, []))
    return [Answer(os.path.dirname(path), e) for e in entries
            if isinstance(e, dict) and e.get("user_answer") in ("agree", "disagree")]


def read_home(root: str) -> tuple[list[Answer], list[str]]:
    """The answered entries of the home, oldest first, and one WARNING line per judge.yaml left out."""
    found, warnings = [], []
    for path in judge_files(root):
        try:
            found += answered(path)
        except yamlio.YamlError as exc:
            if os.path.dirname(path) == root:
                raise
            warnings.append(f"WARNING: {path} left out: {str(exc).splitlines()[0]}")
    order = {id(a): n for n, a in enumerate(found)}
    found.sort(key=lambda a: (str(a.entry.get("date")), os.path.basename(a.folder), order[id(a)]))
    return found, warnings


def ratio(answers: list[Answer]) -> str:
    if not answers:
        return "0/0 -"
    agreed = sum(a.agreed for a in answers)
    return f"{agreed}/{len(answers)} {round(100 * agreed / len(answers))}%"


def proposal(mode: str, every: list[Answer], last_misses: int) -> str:
    earned = bool(every) and autonomy.meets(len(every), sum(a.agreed for a in every), last_misses)
    if mode == "shadow":
        return "leave shadow" if earned else f"- ({len(every)} of {autonomy.LEAVE_MIN})"
    return "-" if earned else "back to shadow"


def disagreement(answer: Answer) -> str:
    e = answer.entry
    return f"  {e.get('id')} {e.get('stop')} {e.get('target')} · {e.get('verdict')} · {e.get('user_note') or ''}"


def lines(root: str) -> list[str]:
    """The retro of the task at `root`. Raises autonomy.Invalid."""
    modes = autonomy.load()
    home, warnings = read_home(root)
    own = [a for a in home if a.folder == root]
    if not own:
        return [NO_STOPS]
    tasks = len({a.folder for a in home})
    out = warnings + [f"retro: {len(own)} answered in this task, {len(home)} in {tasks} "
                      f"task{'' if tasks == 1 else 's'} of the home",
                      ROW.format("category", "mode", "task", "cumulative", "last-10 misses", "proposal")]
    for stop in verdict.STOPS:
        every = [a for a in home if a.entry.get("stop") == stop]
        misses = sum(a.missed for a in every[-autonomy.LEAVE_LAST:])
        out.append(ROW.format(stop, modes[stop]["mode"], ratio([a for a in own if a.entry.get("stop") == stop]),
                              ratio(every), misses, proposal(modes[stop]["mode"], every, misses)))
    disagreed = [disagreement(a) for a in own if not a.agreed]
    return out + (["disagreements:"] + disagreed if disagreed else ["disagreements: none"])
