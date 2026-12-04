"""The tables of a skill's sessions: of one set, or of the sets before and after a date."""
from __future__ import annotations

import statistics
from collections import Counter
from dataclasses import dataclass, field
from datetime import date

import analysis

# Across two sets a total compares per session, a level or a share as it is.
TOTAL, LEVEL, SHARE = "total", "level", "share"
TOP = 10


@dataclass
class Session:
    id: str
    day: date
    title: str
    costed: bool
    segments: list[dict]
    before: list[dict] = field(default_factory=list)
    doc_reads: dict = field(default_factory=dict)

    @property
    def usd(self) -> float:
        return sum(usd(s) for s in self.segments)

    def total(self, key: str) -> float:
        return sum(s.get(key) or 0 for s in self.segments)


class Rounded(float):
    """A rounded number that prints with its own decimals and dumps to JSON as a plain number."""

    def __new__(cls, value: float, digits: int) -> Rounded:
        num = super().__new__(cls, round(value, digits))
        num.digits = digits
        return num

    def __str__(self) -> str:
        return f"{float(self):.{self.digits}f}"


@dataclass
class Value:
    raw: float
    kind: str = TOTAL
    digits: int = 0
    costed: bool = False

    def shown(self, sessions: int = 1, costed: int = 1) -> Rounded | int:
        n = (costed if self.costed else sessions) if self.kind == TOTAL else 1
        value = self.raw / n if n else 0.0
        return Rounded(value, self.digits) if self.digits else round(value)


def money(raw: float) -> Value:
    return Value(raw, TOTAL, 2, costed=True)


@dataclass
class Table:
    title: str
    key: str
    metrics: list[str]
    rows: dict[str, dict[str, Value | str]]
    notes: list[str] = field(default_factory=list)
    apart: dict[str, dict[str, Value]] = field(default_factory=dict)
    comparable: bool = True
    apart_note: str = ""


@dataclass
class Grid:
    title: str
    columns: list[str]
    rows: list[list]
    notes: list[str] = field(default_factory=list)


def usd(segment: dict) -> float:
    return (segment.get("usd") or 0) + (segment.get("agent_usd") or 0)


def p90(values: list[float]) -> float:
    return statistics.quantiles(values, n=10, method="inclusive")[-1] if len(values) > 1 else values[0]


def total(sessions: list[Session], key: str) -> float:
    return sum(s.total(key) for s in sessions)


def metric_table(title: str, rows: dict[str, Value], notes: list[str] | None = None) -> Table:
    return Table(title, "metric", ["value"], {k: {"value": v} for k, v in rows.items()}, notes or [])


def sessions_table(sessions: list[Session]) -> Table:
    costed = [s for s in sessions if s.costed]
    per = [s.usd for s in costed] or [0.0]
    rows = {
        "sessions": Value(len(sessions), LEVEL),
        "US$": money(sum(per)),
        "agent US$": money(total(costed, "agent_usd")),
        "median US$": Value(statistics.median(per), LEVEL, 2),
        "p90 US$": Value(p90(per), LEVEL, 2),
        "max US$": Value(max(per), LEVEL, 2),
        "turns": Value(total(sessions, "turns")),
        "calls": Value(total(sessions, "calls")),
        "human prompts": Value(total(sessions, "human")),
        "active h": Value(total(sessions, "active_s") / 3600, TOTAL, 1),
        "user wait h": Value(total(sessions, "wait_s") / 3600, TOTAL, 1),
    }
    notes = [f"{len(sessions) - len(costed)} sessions without cost"] if len(costed) < len(sessions) else []
    return metric_table("Sessions", rows, notes)


def before_note(sessions: list[Session]) -> str:
    early = [s for s in sessions if s.before]
    spent = sum(usd(seg) for s in early if s.costed for seg in s.before)
    return f"before the skill: US$ {spent:.2f} in {len(early)} sessions"


def tokens_table(sessions: list[Session]) -> Table:
    segments = [seg for s in sessions for seg in s.segments]
    weighted = {name: sum(seg["tokens"].get(name, 0) for seg in segments) * analysis.WEIGHTS[key]
                for key, name in analysis.TOKEN_NAMES.items()}
    all_weight = sum(weighted.values()) or 1
    turns = sum(seg["turns"] for seg in segments)
    costed = [seg for s in sessions if s.costed for seg in s.segments]
    costed_turns = sum(seg["turns"] for seg in costed)
    rows = {f"{name} share %": Value(100 * w / all_weight, SHARE, 1) for name, w in weighted.items()}
    rows["average context"] = Value(sum(seg["context"]["avg"] * seg["turns"] for seg in segments) / (turns or 1), LEVEL)
    rows["turns"] = Value(turns)
    rows["US$ per turn"] = Value(sum(seg["usd"] or 0 for seg in costed) / (costed_turns or 1), LEVEL, 3)
    return metric_table("R-1 Tokens", rows)


def kinds_table(sessions: list[Session]) -> Table:
    usd_by, turns_by = Counter(), Counter()
    for s in sessions:
        for seg in s.segments:
            for kind, k in (seg.get("kinds") or {}).items():
                usd_by[kind] += (k["usd"] or 0) if s.costed else 0
                turns_by[kind] += k["turns"]
    main = sum(usd_by.values()) or 1
    rows = {kind: {"US$": money(usd_by[kind]), "share %": Value(100 * usd_by[kind] / main, SHARE, 1),
                   "turns": Value(turns_by[kind])}
            for kind in sorted(turns_by, key=lambda k: (-usd_by[k], k))}
    agents = sum(s.total("agent_usd") for s in sessions if s.costed)
    rows["subagents"] = {"US$": money(agents), "share %": Value(100 * agents / ((main + agents) or 1), SHARE, 1),
                         "spawns": Value(total(sessions, "agents"))}
    return Table("R-2 Kinds", "kind", ["US$", "share %", "turns", "spawns"], rows,
                 ["kind shares are of the main thread's cost; the subagents' share is of the total"])


def phase_rows(pairs: list[tuple[Session, dict]]) -> dict[str, dict[str, Value]]:
    rows: dict[str, Counter] = {}
    seen: dict[str, set] = {}
    for s, seg in pairs:
        row = rows.setdefault(seg["phase"], Counter())
        seen.setdefault(seg["phase"], set()).add(s.id)
        if s.costed:
            row["usd"] += seg["usd"] or 0
            row["agent"] += seg["agent_usd"] or 0
        row["active"] += seg["active_s"] / 3600
        row["wait"] += seg["wait_s"] / 3600
    return {phase: {"sessions": Value(len(seen[phase]), LEVEL), "US$": money(r["usd"] + r["agent"]),
                    "agent US$": money(r["agent"]), "active h": Value(r["active"], TOTAL, 1),
                    "user wait h": Value(r["wait"], TOTAL, 1)}
            for phase, r in sorted(rows.items(), key=lambda item: -(item[1]["usd"] + item[1]["agent"]))}


def phases_table(sessions: list[Session], skill: str) -> Table:
    rows = phase_rows([(s, seg) for s in sessions for seg in s.segments])
    before = phase_rows([(s, {**seg, "phase": f"{skill}:before"}) for s in sessions for seg in s.before])
    return Table("R-3 Phases", "phase", ["sessions", "US$", "agent US$", "active h", "user wait h"], rows,
                 apart=before,
                 apart_note=f"{skill}:before is the work before the skill's first call, outside every other figure")


def totals_table(sessions: list[Session]) -> Table:
    calls = total(sessions, "calls")
    rows = {"human prompts": Value(total(sessions, "human")),
            "away gaps": Value(total(sessions, "away")),
            "tool error rate %": Value(100 * total(sessions, "errors") / (calls or 1), SHARE, 1)}
    return metric_table("R-3 Totals", rows)


def no_step_table(sessions: list[Session], skill: str) -> Table:
    cost = sum(s.usd for s in sessions if s.costed) or 1
    rows = {}
    for name in (analysis.ADHOC, analysis.NO_STEP):
        phase = f"{skill}:{name}"
        holding = [s for s in sessions if any(seg["phase"] == phase for seg in s.segments)]
        spent = sum(usd(seg) for s in holding if s.costed for seg in s.segments if seg["phase"] == phase)
        rows[phase] = {"sessions": Value(len(holding), LEVEL),
                       "sessions %": Value(100 * len(holding) / len(sessions), SHARE, 1),
                       "US$": money(spent), "cost %": Value(100 * spent / cost, SHARE, 1)}
    return Table("R-4 No step", "phase", ["sessions", "sessions %", "US$", "cost %"], rows)


def parallel_table(sessions: list[Session]) -> Table:
    tool_turns = total(sessions, "tool_turns")
    rows = {"parallel tool turns %": Value(100 * total(sessions, "parallel_turns") / (tool_turns or 1),
                                       SHARE, 1),
            "turns over 10 min": Value(total(sessions, "long_turns"))}
    return metric_table("R-6 Parallelism", rows)


def rereads_table(sessions: list[Session]) -> Table:
    extra = Counter()
    for s in sessions:
        extra.update({doc: n - 1 for doc, n in s.doc_reads.items() if n > 1})
    top = sorted(extra.items(), key=lambda item: (-item[1], item[0]))[:TOP]
    return Table("R-6 Re-reads", "doc", ["re-reads"], {doc: {"re-reads": Value(n)} for doc, n in top},
                 ["reads of a skill doc beyond the first in the same session"])


def top_table(sessions: list[Session]) -> Table:
    costly = sorted((s for s in sessions if s.costed), key=lambda s: (-s.usd, s.id))[:TOP]
    rows = {s.id[:8]: {"start": str(s.day), "US$": money(s.usd), "turns": Value(s.total("turns")), "title": s.title}
            for s in costly}
    return Table("Top sessions", "session", ["start", "US$", "turns", "title"], rows, comparable=False)


def build(sessions: list[Session], skill: str) -> list[Table]:
    tables = [sessions_table(sessions), tokens_table(sessions), kinds_table(sessions),
              phases_table(sessions, skill), totals_table(sessions), no_step_table(sessions, skill),
              parallel_table(sessions), rereads_table(sessions), top_table(sessions)]
    tables[0].notes.append(before_note(sessions))
    return tables


def shown(value: Value | str | None, sessions: int = 1, costed: int = 1):
    return value.shown(sessions, costed) if isinstance(value, Value) else value


def single(table: Table) -> Grid:
    rows = [[key] + [shown(values.get(m)) for m in table.metrics]
            for key, values in (table.rows | table.apart).items()]
    notes = table.notes + ([table.apart_note] if table.apart and table.apart_note else [])
    return Grid(table.title, [table.key] + table.metrics, rows, notes)


@dataclass
class Side:
    name: str
    sessions: list[Session]
    table: Table

    @property
    def label(self) -> str:
        return f"{self.name} ({len(self.sessions)})"

    def shown(self, value: Value) -> Rounded | int:
        return value.shown(len(self.sessions), sum(s.costed for s in self.sessions))


def delta(before: Rounded | int, after: Rounded | int, kind: str) -> Rounded | int | None:
    if kind == SHARE:
        return Rounded(after - before, 1)
    return round(100 * (after - before) / before) if before else None


def zero(template: Value) -> Value:
    return Value(0, template.kind, template.digits, template.costed)


def compare(whole: Table, before: Side, after: Side) -> Grid:
    """Each metric of each row of the whole set, before, after and the change; % columns change in points."""
    columns = [whole.key] + [f"{m} {part}" for m in whole.metrics for part in (before.label, after.label, "Δ")]
    rows = []
    for key in whole.rows:
        row = [key]
        for m in whole.metrics:
            b, a = before.table.rows.get(key, {}).get(m), after.table.rows.get(key, {}).get(m)
            if b is None and a is None:
                row += [None] * 3
                continue
            b, a = b or zero(a), a or zero(b)
            shown_b, shown_a = before.shown(b), after.shown(a)
            row += [shown_b, shown_a, delta(shown_b, shown_a, b.kind)]
        rows.append(row)
    notes = ["(n): sessions on each side; totals per session, Δ in % (in points for % columns)"] + whole.notes
    return Grid(whole.title, columns, rows, notes)


def sides(whole: Table, before: Side, after: Side) -> Grid:
    """The rows of each side, one after the other, for a table whose rows do not compare."""
    rows = [[side.label] + row for side in (before, after) for row in single(side.table).rows]
    return Grid(whole.title, ["side", whole.key] + whole.metrics, rows, whole.notes)


def split(sessions: list[Session], skill: str, day: date) -> list[Grid]:
    groups = ([s for s in sessions if s.day < day], [s for s in sessions if s.day >= day])
    parts = (build(groups[0], skill), build(groups[1], skill))
    grids = []
    for i, whole in enumerate(build(sessions, skill)):
        before, after = Side("before", groups[0], parts[0][i]), Side("after", groups[1], parts[1][i])
        grids.append(compare(whole, before, after) if whole.comparable else sides(whole, before, after))
    return grids


def cell(value) -> str:
    return "-" if value is None else str(value).replace("|", "\\|")


def markdown(title: str, grids: list[Grid]) -> str:
    parts = [f"# {title}"]
    for g in grids:
        lines = [f"## {g.title}", "", "| " + " | ".join(g.columns) + " |", "|" + "---|" * len(g.columns)]
        lines += ["| " + " | ".join(cell(c) for c in row) + " |" for row in g.rows]
        lines += [""] + g.notes if g.notes else []
        parts.append("\n".join(lines))
    return "\n\n".join(parts) + "\n"
