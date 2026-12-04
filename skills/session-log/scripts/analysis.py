"""A session split into phase segments, each with its share of the session's cost and its activity."""
from __future__ import annotations

import re
from functools import cached_property
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from records import is_human, typed_commands

VERSION = 2
NO_SKILL = "none"
# Relative price per token type, from the API price list: a session's cost is split by these.
WEIGHTS = {"input_tokens": 1.0, "cache_creation_input_tokens": 1.25, "cache_read_input_tokens": 0.1,
           "output_tokens": 5.0}
TOKEN_NAMES = {"input_tokens": "input", "output_tokens": "output", "cache_read_input_tokens": "cache_read",
               "cache_creation_input_tokens": "cache_write"}
CONTEXT_FIELDS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")
STEP_READ = re.compile(r"skills[\\/]+([\w-]+)[\\/]+(?:steps|reviews)[\\/]+([\w-]+)\.md")
STEP_TOOLS = {"Read", "Bash", "PowerShell"}
BOOT, ADHOC, NO_STEP = "boot", "adhoc", "no-step"
KINDS = ["skill-doc", "bookkeeping", "agent", "ask-user", "outbound", "build-test", "edit", "explore", "other-shell",
         "other-tool", "text-only"]
SHELLS = {"Bash", "PowerShell"}
SKILL_FILE = re.compile(r"skills[\\/]+(?!skills[\\/])([\w:.-]+)[\\/]+([\w/\\.-]+\.(?:md|yaml))")
BUILD = re.compile(r"\b(mvn|mvnw|pytest|uv run|uv sync|go (?:test|build|vet)|npm|make|ansible|terraform|packer|"
                   r"shellcheck|ruff|pre-commit|bats|java |javac|gradle)\b")
OUTBOUND = re.compile(r"\b(gh |git push|git fetch|curl )")
EXPLORE = re.compile(r"^\s*(?:cd [^;&]+[;&]+\s*)?(cat|grep|rg|sed -n|ls|find|head|tail|wc|git (?:log|show|diff|"
                     r"status|grep|ls-files|branch|worktree list|rev-parse))\b")
GIT_WRITE = re.compile(r"\bgit\b(?:\s+-C\s+(\"[^\"]+\"|'[^']+'|\S+))?[^;&|\n]*?\s(?:commit|add)\b")
LEADING_CD = re.compile(r"^\s*cd\s+(\"[^\"]+\"|'[^']+'|\S+)\s*(?:&&|;)")
MAIN_GUARD = re.compile(r"""^if __name__ == ["']__main__["']""", re.M)
AGENT_TOOLS = {"Agent", "Task"}
# A longer gap before a prompt means the user was away, not waiting on the answer.
AWAY_S = 1800
LONG_TURN_S = 600
CLOCK_FIELDS = ("human", "wait_s", "away", "active_s", "long_turns")
TOOL_KINDS = {"Agent": "agent", "Task": "agent", "AskUserQuestion": "ask-user", "Edit": "edit", "Write": "edit",
              "NotebookEdit": "edit", "Read": "explore", "Grep": "explore", "Glob": "explore"}


@dataclass
class Rules:
    skills_dir: Path
    steps: dict[str, list[str]] = field(default_factory=dict)
    bookkeeping_repos: list[str] = field(default_factory=list)
    outbound_tools: list[str] = field(default_factory=list)

    def skill_steps(self, skill: str) -> set[str]:
        folder = self.skills_dir / skill
        files = [p.stem for sub in ("steps", "reviews") for p in (folder / sub).glob("*.md")]
        return set(files) | set(self.steps.get(skill) or [])

    @cached_property
    def kinds(self) -> Kinds:
        return Kinds(self)


@dataclass
class Segment:
    phase: str
    weight: float = 0.0
    turns: int = 0
    tokens: Counter = field(default_factory=Counter)
    context_sum: int = 0
    context_max: int = 0
    calls: int = 0
    errors: int = 0
    tool_turns: int = 0
    parallel_turns: int = 0
    kind_weight: Counter = field(default_factory=Counter)
    kind_turns: Counter = field(default_factory=Counter)
    scripts: Counter = field(default_factory=Counter)
    active_s: float = 0.0
    wait_s: float = 0.0
    away: int = 0
    human: int = 0
    long_turns: int = 0
    agents: int = 0
    agent_weight: float = 0.0

    def add_usage(self, usage: dict) -> None:
        context = sum(usage.get(k) or 0 for k in CONTEXT_FIELDS)
        self.weight += weight(usage)
        self.turns += 1
        self.context_sum += context
        self.context_max = max(self.context_max, context)
        for key, name in TOKEN_NAMES.items():
            self.tokens[name] += usage.get(key) or 0

    def as_dict(self, rate: float | None) -> dict:
        return {
            "phase": self.phase,
            "usd": usd(self.weight, rate),
            "weight": round(self.weight, 2),
            "turns": self.turns,
            "tokens": {name: self.tokens[name] for name in TOKEN_NAMES.values()},
            "context": {"avg": self.context_sum // self.turns if self.turns else 0, "max": self.context_max},
            "calls": self.calls,
            "errors": self.errors,
            "tool_turns": self.tool_turns,
            "parallel_turns": self.parallel_turns,
            "active_s": int(self.active_s),
            "wait_s": int(self.wait_s),
            "away": self.away,
            "human": self.human,
            "long_turns": self.long_turns,
            "agents": self.agents,
            "agent_usd": usd(self.agent_weight, rate),
            "kinds": {k: {"usd": usd(self.kind_weight[k], rate), "turns": self.kind_turns[k]}
                      for k in KINDS if self.kind_turns[k]},
            "scripts": dict(sorted(self.scripts.items())),
        }


def usd(weight: float, rate: float | None) -> float | None:
    return None if rate is None else round(weight * rate, 6)


def same_path(path: str) -> str:
    """Forward slashes, lower case, Git Bash's /c/ as c:/."""
    p = path.strip("\"'").replace("\\", "/").lower().rstrip("/")
    return re.sub(r"^/([a-z])/", r"\1:/", p)


def entry_scripts(skills_dir: Path) -> tuple[str, ...]:
    """Scripts that run as a command, not the modules and tests beside them."""
    return tuple(sorted({p.name for p in skills_dir.glob("*/scripts/*.py")
                         if MAIN_GUARD.search(p.read_text(encoding="utf-8", errors="replace"))}))


class Kinds:

    def __init__(self, rules: Rules) -> None:
        self.skills = {p.name for p in rules.skills_dir.glob("*") if p.is_dir()}
        names = entry_scripts(rules.skills_dir)
        self.script = re.compile(r"(?:^|[\s/\\\"'])(" + "|".join(map(re.escape, names)) + r")\b") if names else None
        self.repos = {same_path(str(Path(r).expanduser())) for r in rules.bookkeeping_repos}
        self.outbound = [t.lower() for t in rules.outbound_tools]

    def scripts(self, text: str) -> list[str]:
        return [m.group(1) for m in self.script.finditer(text)] if self.script else []

    def skill_doc(self, text: str) -> str | None:
        """`<skill>/<path>` of the first skill file the text names."""
        for m in SKILL_FILE.finditer(text):
            if m.group(1) in self.skills:
                return f"{m.group(1)}/" + re.sub(r"[\\/]+", "/", m.group(2))
        return None

    def commits_bookkeeping(self, command: str, cwd: str | None) -> bool:
        m = GIT_WRITE.search(command)
        if not m:
            return False
        cd = LEADING_CD.match(command)
        target = m.group(1) or (cd.group(1) if cd else cwd)
        return bool(target) and same_path(target) in self.repos

    def of(self, block: dict, cwd: str | None) -> str:
        name, text = block.get("name"), call_text(block)
        if name in SHELLS | {"Read"} and self.skill_doc(text) and not self.scripts(text):
            return "skill-doc"
        if name in SHELLS:
            return self.shell(text, cwd)
        if any(t in (name or "").lower() for t in self.outbound):
            return "outbound"
        return TOOL_KINDS.get(name, "other-tool")

    def shell(self, command: str, cwd: str | None) -> str:
        if self.scripts(command) or self.commits_bookkeeping(command, cwd):
            return "bookkeeping"
        if OUTBOUND.search(command):
            return "outbound"
        if BUILD.search(command):
            return "build-test"
        if ("<<" in command and "python" in command) or re.search(r"\bgit\b.*\bcommit\b", command):
            return "edit"
        return "explore" if EXPLORE.search(command) else "other-shell"


def weight(usage: dict) -> float:
    return sum((usage.get(k) or 0) * w for k, w in WEIGHTS.items())


def subagent_weights(subagents: dict[str, list[dict]]) -> dict[str, float]:
    return {agent: sum(weight(u) for u in message_usage(records).values()) for agent, records in subagents.items()}


def message_usage(records: list[dict]) -> dict:
    """Once per message: a message split over several records repeats its usage."""
    seen = {}
    for r in records:
        m = r.get("message") or {}
        if r.get("type") == "assistant" and isinstance(m.get("usage"), dict):
            seen.setdefault(m.get("id") or id(r), m["usage"])
    return seen


class Splitter:
    """Opens a segment each time the phase changes."""

    def __init__(self, kinds: Kinds) -> None:
        self.kinds = kinds
        self.phase = NO_SKILL
        self.segments: list[Segment] = []
        self.by_message: dict = {}
        self.calls: dict = {}
        self.message_weight: dict = {}
        self.message_kinds: dict = {}
        self.doc_reads: Counter = Counter()
        self.agents: dict[str, Segment] = {}
        self.last_time: datetime | None = None

    def current(self) -> Segment:
        if not self.segments or self.segments[-1].phase != self.phase:
            self.segments.append(Segment(self.phase))
        return self.segments[-1]

    def segment_of(self, message_id) -> Segment:
        if message_id not in self.by_message:
            self.by_message[message_id] = self.current()
        return self.by_message[message_id]

    def clock(self, rec: dict) -> None:
        """Turn lengths, and the wait before each human prompt."""
        stamp = rec.get("timestamp")
        now = datetime.fromisoformat(stamp.replace("Z", "+00:00")) if stamp else None
        if rec.get("type") == "system" and rec.get("subtype") == "turn_duration":
            seconds = (rec.get("durationMs") or 0) / 1000
            self.current().active_s += seconds
            self.current().long_turns += seconds > LONG_TURN_S
        if is_human(rec):
            seg = self.current()
            seg.human += 1
            gap = (now - self.last_time).total_seconds() if now and self.last_time else 0
            if gap > AWAY_S:
                seg.away += 1
            else:
                seg.wait_s += gap
        if now and rec.get("type") in ("assistant", "user", "system"):
            self.last_time = now

    def assistant(self, rec: dict) -> None:
        message = rec.get("message") or {}
        mid = message.get("id") or id(rec)
        uses = [b for b in message.get("content") or [] if isinstance(b, dict) and b.get("type") == "tool_use"]
        first = mid not in self.by_message
        seg = self.segment_of(mid)
        if first and isinstance(message.get("usage"), dict):
            seg.add_usage(message["usage"])
            self.message_weight[mid] = weight(message["usage"])
        for block in uses:
            self.tool_use(seg, mid, block, rec.get("cwd"))

    def tool_use(self, seg: Segment, mid, block: dict, cwd: str | None) -> None:
        kind = self.kinds.of(block, cwd)
        self.message_kinds.setdefault(mid, []).append(kind)
        text = call_text(block)
        if kind == "skill-doc":
            self.doc_reads[self.kinds.skill_doc(text)] += 1
        if block.get("name") in SHELLS:
            seg.scripts.update(self.kinds.scripts(text))
        if block.get("name") in AGENT_TOOLS:
            seg.agents += 1
        seg.calls += 1
        self.calls[block.get("id")] = seg
        per_message = self.calls.setdefault(("message", mid), [])
        per_message.append(block)
        if len(per_message) == 1:
            seg.tool_turns += 1
        elif len(per_message) == 2:
            seg.parallel_turns += 1
        self.phase = next_phase(self.phase, block)

    def tool_results(self, rec: dict) -> None:
        content = (rec.get("message") or {}).get("content")
        result = rec.get("toolUseResult")
        for b in content if isinstance(content, list) else []:
            if not (isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") in self.calls):
                continue
            seg = self.calls[b["tool_use_id"]]
            seg.errors += bool(b.get("is_error"))
            if isinstance(result, dict) and result.get("agentId"):
                self.agents[result["agentId"]] = seg

    def count_kinds(self) -> None:
        for mid, w in self.message_weight.items():
            kind = min(self.message_kinds.get(mid) or ["text-only"], key=KINDS.index)
            self.by_message[mid].kind_weight[kind] += w
            self.by_message[mid].kind_turns[kind] += 1


def skill_commands(records: list[dict]) -> dict[int, tuple[str, list[str]]]:
    """(skill, args) by record index."""
    return {c["index"]: (c["name"], c["args"].split()) for c in typed_commands(records) if c["skill"]}


def command_phase(skill: str, args: list[str], steps: set[str]) -> str:
    """The phase a typed `/<skill> [<slug>] [<step> | free text]` opens."""
    step = next((a for a in args[:2] if a in steps), None)
    if step:
        return f"{skill}:{step}"
    return f"{skill}:{ADHOC if len(args) > 1 else BOOT}"


def fold_empty(segments: list[Segment]) -> list[Segment]:
    """A segment with no turn or call (a lone /clear) adds its clock to the next one."""
    out: list[Segment] = []
    carry = Counter()
    for seg in segments:
        if not seg.turns and not seg.calls and seg is not segments[-1]:
            carry.update({f: getattr(seg, f) for f in CLOCK_FIELDS})
            continue
        for f in CLOCK_FIELDS:
            setattr(seg, f, getattr(seg, f) + carry[f])
        carry = Counter()
        out.append(seg)
    return out


def close_boots(segments: list[Segment]) -> None:
    """A boot never followed by a step of its skill becomes no-step."""
    for i, seg in enumerate(segments):
        skill, _, name = seg.phase.rpartition(":")
        if name != BOOT:
            continue
        later = {s.phase.rpartition(":")[2] for s in segments[i + 1:] if s.phase.startswith(f"{skill}:")}
        if not later - {BOOT, ADHOC, "start"}:
            seg.phase = f"{skill}:{NO_STEP}"


def call_text(block: dict) -> str:
    inp = block.get("input") or {}
    return " ".join(str(inp.get(k, "")) for k in ("file_path", "command", "skill", "path"))


def next_phase(phase: str, block: dict) -> str:
    name = block.get("name")
    if name == "Skill":
        skill = (block.get("input") or {}).get("skill")
        return f"{skill}:start" if skill else phase
    if name in STEP_TOOLS:
        m = STEP_READ.search(call_text(block))
        if m:
            return f"{m.group(1)}:{m.group(2)}"
    return phase


def analyse(records: list[dict], subagents: dict[str, list[dict]], cost_usd: float | None, rules: Rules) -> dict:
    """Segments in order, each with its share of cost_usd."""
    splitter = Splitter(rules.kinds)
    commands = skill_commands(records)
    for i, rec in enumerate(records):
        if i in commands:
            skill, args = commands[i]
            splitter.phase = command_phase(skill, args, rules.skill_steps(skill))
        splitter.clock(rec)
        if rec.get("type") == "assistant":
            splitter.assistant(rec)
        elif rec.get("type") == "user":
            splitter.tool_results(rec)
    splitter.segments = fold_empty(splitter.segments)
    close_boots(splitter.segments)
    splitter.count_kinds()
    agents = subagent_weights(subagents)
    for agent, seg in splitter.agents.items():
        seg.agent_weight += agents.get(agent, 0.0)
    total = sum(s.weight for s in splitter.segments) + sum(agents.values())
    rate = cost_usd / total if cost_usd is not None and total else None
    return {"version": VERSION, "doc_reads": dict(splitter.doc_reads),
            "segments": [s.as_dict(rate) for s in splitter.segments]}
