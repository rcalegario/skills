"""Where the text after a /task target goes: a named step, feedback, continue, a question, an item, or none.

status.py routes its --text here; the rules and word lists are in ../docs/route.md. Reads no file.
Loaded by file path as task_route."""
import re
from typing import Callable, NamedTuple, Optional

TABLE = "route by the SKILL.md table"
ANSWER = "answer by the SKILL.md table"
FEEDBACK_FILE = "steps/feedback.md"
DASHLESS = "MFT"  # milestone, feature and task ids carry no dash: F2.1, not F-2.1
CONTINUE = re.compile(r"(continu|seguir|segue|parou|paramos|onde estamos|retom|resume|pr[oó]xim|next|"
                      r"o q(?:ue)? (?:est[aá] )?falt|what.?s (?:left|missing)|pode ir|vamos l[aá])", re.I)
ITEM = re.compile(r"(?<![\w-])(?:(AC)-?(\d+(?:\.\d+)*)|(FU|[DVPJRX])-?(\d+)|([%s])(\d+(?:\.\d+)*))(?![\w-])"
                  % DASHLESS, re.I)
PR_WORDS = re.compile(r"(coment[aá]ri|comment|copilot|\bCI\b|pipeline|nova base|new base|rebase|conflit|conflict|"
                      r"github action|workflow run)", re.I)
GENERIC_FEEDBACK = re.compile(r"(review|\bchecks?\b|\bbase\b|falh|fail)", re.I)
PR_REF = re.compile(r"(?:\bPR\s*#?\d+|#\d{2,}|/pull/\d+|\bpull request\b|\bPRs?\b)", re.I)
QUESTION = re.compile(r"\?|^\W*(?:me )?(?:explica|como|por ?qu[eê]|qual|quais|quando|o que [eé]|why|how|what|which|"
                      r"explain)\b", re.I)
KINDS = {"AC": "requirement", "D": "decision", "V": "validation", "P": "pending", "FU": "follow-up", "J": "journal", "R": "finding",
         "X": "item", "M": "milestone", "F": "feature", "T": "task"}


class Route(NamedTuple):
    route: str
    why: str
    read: Optional[str]  # the step file to read; None when the next move is the SKILL.md table
    next: str


def follow(step: dict) -> str:
    """What a step says to read: its file, then /flow's when it has one. The Step line and the Route line share it."""
    if not step.get("read"):
        return "follow the Step line"
    return "read %s" % step["read"] + (", then /flow %s" % step["flow"] if step.get("flow") else "")


def ids_in(text: str) -> list[str]:
    """The item ids the text names, in order, written as the task writes them (p2 is P-2, f2.1 is F2.1)."""
    found = []
    for match in ITEM.finditer(text):
        prefix, number = (g for g in match.groups() if g)
        prefix = prefix.upper()
        ident = prefix + number if prefix in DASHLESS else "%s-%s" % (prefix, number)
        if ident not in found:
            found.append(ident)
    return found


def kind(ident: str) -> str:
    return KINDS[re.match(r"[A-Z]+", ident).group(0)]


def is_feedback(text: str) -> bool:
    """PR words, or a word as common in task talk (fail, check, review, base) next to a PR reference."""
    return bool(PR_WORDS.search(text) or (GENERIC_FEEDBACK.search(text) and PR_REF.search(text)))


def route(text: str, step: dict, commands: dict, known: list[str]) -> Route:
    """text: the words after the target; step: step.py's next step; commands: each /task command and its step;
    known: the ids of ids_in(text) the task defines."""
    words = text.split()
    first = words[0].lower() if words else ""
    feedback = Route("feedback", "PR feedback words", FEEDBACK_FILE, "read " + FEEDBACK_FILE)
    if first in commands:
        rest = text.split(None, 1)[1] if len(words) > 1 else ""
        if is_feedback(rest) and PR_REF.search(rest):
            return feedback
        named = commands[first]
        return Route("step %s" % first, "named", named.get("read"), follow(named))
    if is_feedback(text) and (PR_REF.search(text) or not QUESTION.search(text)):
        return feedback
    if not words or CONTINUE.search(text):
        return Route("continue", "continue words" if words else "no text", step.get("read"), follow(step))
    if QUESTION.search(text):
        return Route("question", "question cue", None, ANSWER)
    if known:
        return Route("item %s" % known[0], "no word cue", step.get("read"), follow(step))
    return Route("none", "no signal", None, TABLE)


def routed(text: str, step: dict, commands: dict, defined: Callable[[str], object]) -> tuple[Route, Optional[tuple]]:
    """The route of text, and the (kind, id) of the first id it names that defined() finds in the task."""
    known = [i for i in ids_in(text) if defined(i)]
    return route(text, step, commands, known), ((kind(known[0]), known[0]) if known else None)


def line(r: Route) -> str:
    return "Route: %s - %s · %s" % (r.route, r.why, r.next)
