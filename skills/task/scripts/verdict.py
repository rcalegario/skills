"""verdict.py - the judge's answer block: the values ../judge/rubric.md allows and the rules a verdict follows.

`task.py judge` (commands.py) refuses an answer that breaks them, and checks.py fails a judge.yaml entry
that does. Loaded by file path as `task_verdict` (see the skill's CLAUDE.md).
"""
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", ".."))

from lib import yamlio  # noqa: E402

STOPS = ("spec", "build-ask", "findings", "manual-checks", "pr-open", "feedback", "close")
VERDICTS = ("pass", "pass-with-notes", "escalate")
PASSING = VERDICTS[:2]
SIGNALS = ("uncovered-decision", "against-decision", "scope-change", "irreversible", "doubt")
MODES = ("user", "shadow", "auto")
USER_ANSWERS = (None, "agree", "disagree")
KEYS = ("verdict", "reason", "signals", "notes")

FENCE = re.compile(r"^```[\w-]*[ \t]*\n(.*?)^```[ \t]*$", re.M | re.S)


class Malformed(Exception):
    pass


def answer(text):
    """The last fenced `judge:` block of `text`; Malformed when absent or against the rubric."""
    body = next((b for b in reversed(FENCE.findall(text)) if re.match(r"\s*judge:", b)), None)
    if body is None:
        raise Malformed("the answer has no `judge:` block")
    try:
        block = (yamlio.parse(body, "the `judge:` block") or {}).get("judge")
    except yamlio.YamlError as exc:
        raise Malformed(str(exc).splitlines()[0])
    if not isinstance(block, dict):
        raise Malformed("`judge:` must hold a mapping")
    faults = ["missing %s" % k for k in KEYS if k not in block]
    faults += ["unknown key %s" % k for k in block if k not in KEYS]
    faults += problems(block) if not faults else []
    if faults:
        raise Malformed("; ".join(faults))
    return block


def problems(entry):
    out = []
    verdict = entry.get("verdict")
    if verdict not in VERDICTS:
        out.append("verdict %s is not one of %s" % (verdict, ", ".join(VERDICTS)))
    if not isinstance(entry.get("reason"), str) or not entry["reason"].strip():
        out.append("reason must be a non-empty text")
    signals, notes = entry.get("signals"), entry.get("notes")
    if not isinstance(signals, list):
        out.append("signals must be a list")
        signals = []
    out += ["unknown signal %s" % s for s in signals if s not in SIGNALS]
    if verdict == "escalate" and not signals:
        out.append("escalate names no signal")
    if verdict in PASSING and signals:
        out.append("signals must be empty unless the verdict is escalate")
    if not isinstance(notes, list) or not all(isinstance(n, str) and n.strip() for n in notes):
        out.append("notes must be a list of texts")
    elif verdict == "pass" and notes:
        out.append("pass has notes: the verdict is pass-with-notes")
    elif verdict == "pass-with-notes" and not notes:
        out.append("pass-with-notes has no notes")
    return out
