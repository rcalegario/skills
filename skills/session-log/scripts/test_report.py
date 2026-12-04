"""Tests for the tables sessions.py report prints and saves, from the analysis kept in each session file."""
import json
import os
import re
import sys

import pytest
import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analysis  # noqa: E402
from test_sessions import run  # noqa: E402


@pytest.fixture
def home(tmp_path):
    (tmp_path / "skills").mkdir()
    (tmp_path / "projects" / "-p").mkdir(parents=True)
    return tmp_path


def seg(phase, usd=1.0, agent_usd=0.0, **extra):
    s = {"phase": phase, "usd": usd, "weight": 100.0, "turns": 1,
         "tokens": {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}, "context": {"avg": 0, "max": 0},
         "calls": 0, "errors": 0, "tool_turns": 0, "parallel_turns": 0, "active_s": 0, "wait_s": 0, "away": 0,
         "human": 0, "long_turns": 0, "agents": 0, "agent_usd": agent_usd, "kinds": {}, "scripts": {}}
    s.update(extra)
    return s


def stored(home, sid, day, segments, skills=("task",), opened=None, cost=True, title="t", doc_reads=None):
    """A session log and its fresh, analysed file, so report reads the file as written here."""
    log = home / "projects" / "-p" / f"{sid}.jsonl"
    log.write_text("{}\n")
    if not cost:
        segments = [{**s, "usd": None, "agent_usd": None} for s in segments]
    d = {"session": sid, "start": f"{day}T12:00:00Z", "title": title,
         "cost_usd": sum(s["usd"] + s["agent_usd"] for s in segments) if cost else None,
         "skills": {s: 1 for s in skills}, "start_skill": {"name": opened, "args": ""} if opened else None,
         "analysis": {"version": analysis.VERSION, "doc_reads": doc_reads or {}, "segments": segments}}
    path = home / "out" / day / f"{sid}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(d))
    t = log.stat().st_mtime + 10
    os.utime(path, (t, t))


def report(home, capsys, *args):
    config = home / "config.yaml"
    config.write_text(yaml.safe_dump({"out": str(home / "out"), "skills_dir": str(home / "skills")}))
    return run(capsys, "--config", str(config), "report", *args, "--projects", str(home / "projects"))


def rows(out, title):
    """The rows of the table under `## <title>`, each a list of its cells."""
    section = out.split(f"## {title}\n", 1)[1].split("\n## ", 1)[0]
    lines = [line for line in section.splitlines() if line.startswith("|")][2:]
    return [[c.strip() for c in re.split(r"(?<!\\)\|", line.strip("|"))] for line in lines]


def table(out, title):
    return {r[0]: r[1:] for r in rows(out, title)}


def test_sessions_table_counts_the_skill_sessions_in_window(home, capsys):
    stored(home, "a", "2026-11-14", [seg("task:start", 2.0, 1.0, turns=3, calls=4, human=2, active_s=3600)])
    stored(home, "b", "2026-11-20", [seg("task:plan", 4.0, wait_s=1800)])
    stored(home, "c", "2026-11-14", [seg("flow:spec", 8.0)], skills=("flow",))
    stored(home, "d", "2026-11-30", [seg("task:plan", 16.0)])
    code, out, err = report(home, capsys, "task", "--since", "2026-11-01", "--until", "2026-11-25")
    assert code == 0, err
    assert out.startswith("# task sessions, 2026-11-01..2026-11-25\n")
    assert err.strip() == "2 sessions: 0 analysed, 3 up to date"
    assert table(out, "Sessions") == {
        "sessions": ["2"], "US$": ["7.00"], "agent US$": ["1.00"], "median US$": ["3.50"], "p90 US$": ["3.90"],
        "max US$": ["4.00"], "turns": ["4"], "calls": ["4"], "human prompts": ["2"], "active h": ["1.0"],
        "user wait h": ["0.5"]}


def test_work_before_the_skill_is_its_own_phase_and_total(home, capsys):
    stored(home, "a", "2026-11-14", [seg("none", 1.0, turns=5), seg("task:start", 2.0), seg("code-review:start", 3.0)])
    stored(home, "b", "2026-11-14", [seg("task:boot", 4.0)])
    out = report(home, capsys, "task")[1]
    assert table(out, "Sessions")["US$"] == ["9.00"]
    assert table(out, "Sessions")["turns"] == ["3"]
    assert "before the skill: US$ 1.00 in 1 sessions" in out
    assert rows(out, "R-3 Phases")[-1] == ["task:before", "1", "1.00", "0.00", "0.0", "0.0"]
    assert "task:before is the work before the skill's first call" in out
    assert sum(float(r[2]) for r in rows(out, "R-3 Phases")[:-1]) == 9.0


def tokens(i=0, o=0, cr=0, cw=0):
    return {"input": i, "output": o, "cache_read": cr, "cache_write": cw}


def test_tokens_table(home, capsys):
    stored(home, "a", "2026-11-14", [seg("task:boot", 3.0, turns=2, tokens=tokens(i=100, o=20),
                                         context={"avg": 1000, "max": 2000})])
    stored(home, "b", "2026-11-14", [seg("task:plan", 1.0, turns=2, tokens=tokens(cr=1000, cw=80),
                                         context={"avg": 3000, "max": 3000})])
    stored(home, "c", "2026-11-14", [seg("task:plan", 9.0, turns=4)], cost=False)
    assert table(report(home, capsys, "task")[1], "R-1 Tokens") == {
        "input share %": ["25.0"], "output share %": ["25.0"], "cache_read share %": ["25.0"],
        "cache_write share %": ["25.0"], "average context": ["1000"], "turns": ["8"], "US$ per turn": ["1.000"]}


def kinds(**usd_turns):
    return {k: {"usd": u, "turns": t} for k, (u, t) in usd_turns.items()}


def test_kinds_table(home, capsys):
    stored(home, "a", "2026-11-14", [seg("task:boot", 3.0, 2.0, agents=1, kinds=kinds(explore=(1.0, 2), edit=(2.0, 1)))])
    stored(home, "b", "2026-11-14", [seg("task:plan", 1.0, 1.0, agents=2, kinds=kinds(explore=(1.0, 3)))])
    stored(home, "c", "2026-11-14", [seg("task:plan", 5.0, kinds=kinds(edit=(5.0, 4)))], cost=False)
    assert rows(report(home, capsys, "task")[1], "R-2 Kinds") == [
        ["edit", "2.00", "50.0", "5", "-"],
        ["explore", "2.00", "50.0", "5", "-"],
        ["subagents", "3.00", "42.9", "-", "3"]]


def test_phases_table(home, capsys):
    stored(home, "a", "2026-11-14", [seg("task:boot", 1.0, active_s=1800, human=2, calls=10, errors=1),
                                     seg("task:plan", 4.0, 2.0, wait_s=3600, away=1)])
    stored(home, "b", "2026-11-14", [seg("task:plan", 3.0, active_s=1800, human=1, calls=10, errors=0)])
    out = report(home, capsys, "task")[1]
    assert rows(out, "R-3 Phases") == [["task:plan", "2", "9.00", "2.00", "0.5", "1.0"],
                                       ["task:boot", "1", "1.00", "0.00", "0.5", "0.0"]]
    assert table(out, "R-3 Totals") == {"human prompts": ["3"], "away gaps": ["1"], "tool error rate %": ["5.0"]}


def test_opened_keeps_sessions_opened_with_the_skill(home, capsys):
    stored(home, "a", "2026-11-14", [seg("task:boot", 2.0)], opened="task")
    stored(home, "b", "2026-11-14", [seg("none"), seg("task:start", 4.0)], opened="grilling")
    assert table(report(home, capsys, "task")[1], "Sessions")["sessions"] == ["2"]
    assert table(report(home, capsys, "task", "--opened")[1], "Sessions")["US$"] == ["2.00"]


def test_no_session_saves_nothing(home, capsys):
    stored(home, "a", "2026-11-14", [seg("task:boot")])
    code, out, _ = report(home, capsys, "flow")
    assert (code, out.strip()) == (0, "0 sessions of flow")
    assert not (home / "out" / "reports").exists()


def test_session_without_cost(home, capsys):
    stored(home, "a", "2026-11-14", [seg("task:boot", 2.0)])
    stored(home, "b", "2026-11-14", [seg("task:boot", 5.0, turns=4)], cost=False)
    out = report(home, capsys, "task")[1]
    sessions = table(out, "Sessions")
    assert (sessions["sessions"], sessions["US$"], sessions["max US$"], sessions["turns"]) == (
        ["2"], ["2.00"], ["2.00"], ["5"])
    assert "1 sessions without cost" in out


def test_no_step_table(home, capsys):
    stored(home, "a", "2026-11-14", [seg("task:adhoc", 2.0), seg("task:plan", 2.0)])
    stored(home, "b", "2026-11-14", [seg("task:no-step", 1.0)])
    stored(home, "c", "2026-11-14", [seg("task:adhoc", 5.0)], cost=False)
    stored(home, "d", "2026-11-14", [seg("task:plan", 5.0)])
    assert rows(report(home, capsys, "task")[1], "R-4 No step") == [
        ["task:adhoc", "2", "50.0", "2.00", "20.0"],
        ["task:no-step", "1", "25.0", "1.00", "10.0"]]


def test_parallelism_table(home, capsys):
    stored(home, "a", "2026-11-14", [seg("task:boot", tool_turns=6, parallel_turns=1, long_turns=2)],
           doc_reads={"task/SKILL.md": 3, "flow/SKILL.md": 1})
    stored(home, "b", "2026-11-14", [seg("task:plan", tool_turns=4, parallel_turns=1)],
           doc_reads={"task/SKILL.md": 2, "flow/reference/approvals.md": 4})
    out = report(home, capsys, "task")[1]
    assert table(out, "R-6 Parallelism") == {"parallel tool turns %": ["20.0"], "turns over 10 min": ["2"]}
    assert rows(out, "R-6 Re-reads") == [["flow/reference/approvals.md", "3"], ["task/SKILL.md", "3"]]


def test_top_sessions_table(home, capsys):
    for i in range(12):
        stored(home, f"{i:02d}-session-xyz", "2026-11-14", [seg("task:plan", float(i), turns=i)], title=f"t{i} a|b")
    stored(home, "free", "2026-11-14", [seg("task:plan", 99.0)], cost=False)
    top = rows(report(home, capsys, "task")[1], "Top sessions")
    assert len(top) == 10
    assert top[0] == ["11-sessi", "2026-11-14", "11.00", "11", r"t11 a\|b"]
    assert [r[2] for r in top][-1] == "2.00"


def split_sessions(home):
    stored(home, "a", "2026-11-10", [seg("task:plan", 2.0, turns=2, kinds=kinds(explore=(2.0, 2)))])
    stored(home, "b", "2026-11-12", [seg("task:plan", 4.0, turns=4, kinds=kinds(explore=(4.0, 4)))])
    stored(home, "c", "2026-11-20", [seg("none", 1.0), seg("task:plan", 9.0, turns=3,
                                                           kinds=kinds(explore=(4.5, 1), edit=(4.5, 2)))])


def test_split_shows_before_after_and_delta(home, capsys):
    split_sessions(home)
    code, out, err = report(home, capsys, "task", "--split", "2026-11-15")
    assert code == 0, err
    assert out.startswith("# task sessions, 2026-11-10..2026-11-20, split at 2026-11-15\n")
    assert "| metric | value before (2) | value after (1) | value Δ |" in out
    assert "| kind | US$ before (2) | US$ after (1) | US$ Δ |" in out
    sessions = table(out, "Sessions")
    assert sessions["sessions"] == ["2", "1", "-50"]
    assert sessions["US$"] == ["3.00", "9.00", "200"]
    assert sessions["turns"] == ["3", "3", "0"]
    assert table(out, "R-2 Kinds")["explore"][:6] == ["3.00", "4.50", "50", "100.0", "50.0", "-50.0"]
    assert table(out, "R-2 Kinds")["edit"][:6] == ["0.00", "4.50", "-", "0.0", "50.0", "50.0"]
    assert "before the skill: US$ 1.00 in 1 sessions" in out
    assert "task:before" not in table(out, "R-3 Phases")
    assert "task:before is the work" not in out
    assert [r[0] for r in rows(out, "Top sessions")] == ["before (2)", "before (2)", "after (1)"]


def test_split_with_an_empty_side_fails(home, capsys):
    split_sessions(home)
    code, out, err = report(home, capsys, "task", "--split", "2026-11-01")
    assert (code, out, err.splitlines()[-1]) == (1, "", "no session of task before 2026-11-01")
    code, out, err = report(home, capsys, "task", "--split", "2026-12-01")
    assert (code, out, err.splitlines()[-1]) == (1, "", "no session of task from 2026-12-01")
    assert not (home / "out" / "reports").exists()


def test_every_run_is_saved(home, capsys):
    split_sessions(home)
    reports = home / "out" / "reports"
    out = report(home, capsys, "task")[1]
    assert (reports / "task-2026-11-10..2026-11-20.md").read_text(encoding="utf-8") == out
    assert json.loads((reports / "task-2026-11-10..2026-11-20.json").read_text(encoding="utf-8"))["skill"] == "task"
    (reports / "task-2026-11-01..2026-11-20-split-2026-11-15.md").write_text("old")
    out = report(home, capsys, "task", "--since", "2026-11-01", "--split", "2026-11-15")[1]
    assert (reports / "task-2026-11-01..2026-11-20-split-2026-11-15.md").read_text(encoding="utf-8") == out
    assert (reports / "task-2026-11-01..2026-11-20-split-2026-11-15.json").is_file()


def test_report_name_keeps_to_safe_characters(home, capsys):
    stored(home, "a", "2026-11-10", [seg("mp:grill:start")], skills=("mp:grill",))
    stored(home, "b", "2026-11-10", [seg("../x:start")], skills=("../x",))
    assert report(home, capsys, "mp:grill")[0] == 0
    assert report(home, capsys, "../x")[0] == 0
    names = sorted(p.name for p in (home / "out" / "reports").iterdir())
    assert names == ["..-x-2026-11-10..2026-11-10.json", "..-x-2026-11-10..2026-11-10.md",
                     "mp-grill-2026-11-10..2026-11-10.json", "mp-grill-2026-11-10..2026-11-10.md"]


def test_json_prints_only_the_json(home, capsys):
    split_sessions(home)
    code, out, err = report(home, capsys, "task", "--json")
    doc = json.loads(out)
    assert (code, err.strip()) == (0, "3 sessions: 0 analysed, 3 up to date")
    assert {k: doc[k] for k in ("skill", "since", "until", "split")} == {
        "skill": "task", "since": "2026-11-10", "until": "2026-11-20", "split": None}
    assert doc["generated"].startswith("20")
    assert doc["sessions"][2] == {"id": "c", "start": "2026-11-20", "cost_usd": 9.0,
                                  "phases": {"task:before": 1.0, "task:plan": 9.0}}
    assert doc["tables"]["Sessions"]["columns"] == ["metric", "value"]
    assert ["US$", 15.0] in doc["tables"]["Sessions"]["rows"]
    saved = (home / "out" / "reports" / "task-2026-11-10..2026-11-20.json").read_text(encoding="utf-8")
    assert json.loads(saved) == doc
