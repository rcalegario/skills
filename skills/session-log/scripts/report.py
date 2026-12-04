"""sessions.py report: bring each session's analysis up to date and measure the sessions of one skill."""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import analysis
import sessions
import tables


@dataclass
class Window:
    since: date | None = None
    until: date | None = None

    def holds(self, day: date | None) -> bool:
        return bool(day) and (not self.since or day >= self.since) and (not self.until or day <= self.until)

    def may_hold(self, logs: list[Path]) -> bool:
        """False when every log was last written before the window opens."""
        if not self.since:
            return True
        opens = datetime.combine(self.since, datetime.min.time()).timestamp()
        return max(log.stat().st_mtime for log in logs) >= opens


def load_rules(config: Path) -> analysis.Rules:
    cfg = sessions.yamlio.load_text(config.read_text(encoding="utf-8")) or {}
    skills_dir = Path(cfg.get("skills_dir") or Path.home() / ".claude" / "skills").expanduser()
    return analysis.Rules(skills_dir, cfg.get("steps") or {}, cfg.get("bookkeeping_repos") or [],
                          cfg.get("outbound_tools") or [])


def read_file(out: Path, session: str) -> dict | None:
    files = sessions.session_files(out, session)
    return sessions.yamlio.load_text(files[0].read_text(encoding="utf-8")) or {} if files else None


def analysed(out: Path, session: str, logs: list[Path], rules: analysis.Rules) -> tuple[dict | None, bool]:
    """The digest with a current analysis, and whether it had to be written."""
    d = read_file(out, session)
    if d is not None and sessions.is_fresh(out, session, logs):
        if (d.get("analysis") or {}).get("version") == analysis.VERSION:
            return d, False
    return sessions.write_session(out, session, logs, rules), True


def start_day(d: dict) -> date | None:
    return sessions.local_date(d["start"]) if d.get("start") else None


@dataclass
class Query:
    skill: str
    window: Window
    opened: bool = False
    split: date | None = None
    as_json: bool = False

    def takes(self, d: dict) -> bool:
        if self.skill not in (d.get("skills") or {}):
            return False
        return not self.opened or (d.get("start_skill") or {}).get("name") == self.skill


@dataclass
class Report:
    skill: str
    since: date
    until: date
    split: date | None
    chosen: list[tables.Session]

    @classmethod
    def of(cls, query: Query, chosen: list[tables.Session]) -> Report:
        since = query.window.since or min(s.day for s in chosen)
        until = query.window.until or max(s.day for s in chosen)
        return cls(query.skill, since, until, query.split, chosen)

    @property
    def name(self) -> str:
        skill = re.sub(r"[^\w.-]", "-", self.skill)
        return f"{skill}-{self.since}..{self.until}" + (f"-split-{self.split}" if self.split else "")

    def grids(self) -> list[tables.Grid]:
        if self.split:
            return tables.split(self.chosen, self.skill, self.split)
        return [tables.single(t) for t in tables.build(self.chosen, self.skill)]

    def markdown(self, grids: list[tables.Grid]) -> str:
        title = f"{self.skill} sessions, {self.since}..{self.until}"
        return tables.markdown(title + (f", split at {self.split}" if self.split else ""), grids)

    def json(self, grids: list[tables.Grid]) -> str:
        doc = {"skill": self.skill, "since": str(self.since), "until": str(self.until),
               "split": str(self.split) if self.split else None,
               "generated": datetime.now().astimezone().isoformat(timespec="seconds"),
               "sessions": [session_entry(s, self.skill) for s in self.chosen],
               "tables": {g.title: {"columns": g.columns, "rows": g.rows, "notes": g.notes} for g in grids}}
        return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def session_entry(s: tables.Session, skill: str) -> dict:
    phases: dict[str, float | None] = {}
    for seg in [{**b, "phase": f"{skill}:before"} for b in s.before] + s.segments:
        phases[seg["phase"]] = (phases.get(seg["phase"]) or 0) + tables.usd(seg) if s.costed else None
    return {"id": s.id, "start": str(s.day), "cost_usd": round(s.usd, 6) if s.costed else None, "phases": phases}


def refreshed(out: Path, projects: Path, window: Window, rules: analysis.Rules) -> tuple[list[dict], int]:
    """The digests of the sessions starting in the window, each with a current analysis, and how many were written."""
    digests, written = [], 0
    for session, logs in sessions.log_groups(sessions.long_path(projects)).items():
        if not window.may_hold(logs):
            continue
        d, wrote = read_file(out, session), False
        if d is None:
            d, wrote = sessions.write_session(out, session, logs, rules, window.holds), True
        if d is None or not window.holds(start_day(d)):
            continue
        if not wrote:
            d, wrote = analysed(out, session, logs, rules)
        if d is not None:
            digests.append(d)
            written += wrote
    return digests, written


def cut(d: dict, skill: str) -> tables.Session:
    """The session from its first segment of the skill on; the segments before it kept apart."""
    segments = d["analysis"]["segments"]
    first = next((i for i, s in enumerate(segments) if s["phase"].startswith(f"{skill}:")), len(segments))
    return tables.Session(d["session"], start_day(d), d.get("title") or "", d.get("cost_usd") is not None,
                          segments[first:], segments[:first], d["analysis"].get("doc_reads") or {})


def empty_side(query: Query, chosen: list[tables.Session]) -> str | None:
    """Why a split cannot compare: no session on one of its sides."""
    if not query.split:
        return None
    early = sum(s.day < query.split for s in chosen)
    if early in (0, len(chosen)):
        return f"no session of {query.skill} {'before' if not early else 'from'} {query.split}"
    return None


def save(out: Path, name: str, text: str, doc: str) -> None:
    folder = out / "reports"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.md").write_text(text, encoding="utf-8")
    (folder / f"{name}.json").write_text(doc, encoding="utf-8")


def run(out: Path, projects: Path, query: Query, rules: analysis.Rules) -> int:
    digests, written = refreshed(out, projects, query.window, rules)
    chosen = [cut(d, query.skill) for d in digests if query.takes(d)]
    print(f"{len(chosen)} sessions: {written} analysed, {len(digests) - written} up to date", file=sys.stderr)
    if not chosen:
        print(f"0 sessions of {query.skill}")
        return 0
    problem = empty_side(query, chosen)
    if problem:
        print(problem, file=sys.stderr)
        return 1
    result = Report.of(query, chosen)
    grids = result.grids()
    text, doc = result.markdown(grids), result.json(grids)
    save(out, result.name, text, doc)
    print(doc if query.as_json else text, end="")
    return 0
