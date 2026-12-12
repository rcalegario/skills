"""autonomy.py - the mode and judge model of each stop category, from ../autonomy.yaml or its example.

`task.py autonomy` shows and flips them; `task.py judge` reads them. Loaded by file path as `task_autonomy`
(see the skill's CLAUDE.md).
"""
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))

from lib import modules  # noqa: E402
from lib import yamlio  # noqa: E402

verdict = modules.load(os.path.join(HERE, "verdict.py"), "task_verdict")

FILE = os.path.join(HERE, "..", "autonomy.yaml")
EXAMPLE = os.path.join(HERE, "..", "autonomy.example.yaml")
MODES = ("shadow", "auto")
MODELS = ("opus", "sonnet", "haiku")
FIELDS = {"mode": MODES, "model": MODELS}
SAMPLE = 0.2  # the share of passing auto stops that still go to the owner
LEAVE_MIN = 15
LEAVE_AGREE = 0.9
LEAVE_LAST = 10


class Invalid(Exception):
    pass


def source() -> str:
    return FILE if os.path.exists(FILE) else EXAMPLE


def load() -> dict[str, dict[str, str]]:
    """{category: {mode, model}} from the file in use; Invalid naming every fault."""
    path = source()
    try:
        data = yamlio.load(path, None)
    except yamlio.YamlError as exc:
        raise Invalid(str(exc).splitlines()[0])
    if not isinstance(data, dict):
        raise Invalid("%s must map each category to its mode and model" % os.path.basename(path))
    faults = ["%s misses category %s" % (os.path.basename(path), c) for c in verdict.STOPS if c not in data]
    faults += ["%s: unknown category %s" % (os.path.basename(path), c) for c in data if c not in verdict.STOPS]
    for category in (c for c in verdict.STOPS if c in data):
        entry = data[category] if isinstance(data[category], dict) else {}
        faults += ["%s: %s %s is not one of %s" % (category, k, entry.get(k), ", ".join(allowed))
                   for k, allowed in FIELDS.items() if entry.get(k) not in allowed]
    if faults:
        raise Invalid("; ".join(faults))
    return data


def meets(answered: int, agreed: int, last_misses: int) -> bool:
    """Whether a category's answers earn it auto: enough of them, enough agreed, no recent miss."""
    return answered >= LEAVE_MIN and agreed / answered >= LEAVE_AGREE and last_misses == 0


def drawn() -> bool:
    return random.random() < SAMPLE


def who(mode: str, verdict_name: str) -> str:
    """Who answers a stop the judge ruled, as the end of the line `task.py judge` prints."""
    if mode == "shadow":
        return "ask the user: shadow"
    if verdict_name not in verdict.PASSING:
        return "ask the user: escalate"
    return "ask the user: sample" if drawn() else "go on: auto"


def flip(category: str, changes: list[tuple[str, str]]) -> list[str]:
    """Set each (field, value) of `changes` on `category` in autonomy.yaml, made from the example when missing."""
    if category not in verdict.STOPS:
        raise Invalid("unknown category %s: one of %s" % (category, ", ".join(verdict.STOPS)))
    for field, value in changes:
        if value not in FIELDS[field]:
            raise Invalid("%s %s is not one of %s" % (field, value, ", ".join(FIELDS[field])))
    entry = dict(load()[category])
    old = dict(entry)
    entry.update(changes)
    with open(source(), encoding="utf-8", newline="") as fh:
        text = fh.read()
    line = re.compile(r"^(%s:[ \t]*)\{.*\}" % re.escape(category), re.M)
    if len(line.findall(text)) != 1:
        raise Invalid("%s: category %s is not on one `%s: {mode: ..., model: ...}` line"
                      % (os.path.basename(source()), category, category))
    text = line.sub(lambda m: "%s{mode: %s, model: %s}" % (m.group(1), entry["mode"], entry["model"]), text)
    with open(FILE, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    return ["%s %s: %s -> %s" % (category, f, old[f], entry[f]) for f, _ in changes]
