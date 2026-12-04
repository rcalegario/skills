"""Tests for the per-session analysis that sessions.py report keeps in each session file."""
import io
import os
import sys

import pytest
import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sessions  # noqa: E402
from test_sessions import SID, Log, run, usage, utc  # noqa: E402, F401

TASK_STEP = "/home/u/.claude/skills/task/steps/plan.md"


@pytest.fixture
def home(tmp_path):
    """A skills folder with the task skill's step files, and the config that points at it."""
    skills = tmp_path / "skills"
    for name in ("steps/plan.md", "steps/decide.md", "scripts/model.py", "scripts/test_task.py"):
        (skills / "task" / name).parent.mkdir(parents=True, exist_ok=True)
        (skills / "task" / name).write_text("x")
    (skills / "task" / "scripts" / "task.py").write_text('if __name__ == "__main__":\n    main()\n')
    return tmp_path


def write_config(home, **extra):
    path = home / "config.yaml"
    path.write_text(yaml.safe_dump({"out": str(home / "out"), "skills_dir": str(home / "skills"), **extra}))
    return path


def save(home, log):
    return log.write(home / "projects" / "-p" / f"{log.sid}.jsonl")


def report(home, capsys, *args, **extra):
    return run(capsys, "--config", str(write_config(home, **extra)), "report", *args,
               "--projects", str(home / "projects"))


def session_file(home, sid=SID):
    return home / "out" / "2026-11-14" / f"{sid}.yaml"


def analysis(home, sid=SID):
    return yaml.safe_load(session_file(home, sid).read_text())["analysis"]


def phases(home):
    return [s["phase"] for s in analysis(home)["segments"]]


def skill_session():
    return (Log().prompt()
            .bash("ls", usage=usage(10, 10, 1000, 100))
            .call("Skill", {"skill": "task"}, usage=usage(10, 10, 1000, 100))
            .call("Read", {"file_path": TASK_STEP}, usage=usage(10, 10, 1000, 100))
            .bash("pytest", usage=usage(10, 10, 1000, 100))
            .record(type="cost-state", startTime=1, totalCostUSD=2.0))


def test_report_writes_ordered_segments(home, capsys):
    save(home, skill_session())
    code, out, err = report(home, capsys, "task")
    assert code == 0, err
    assert err.strip() == "1 sessions: 1 analysed, 0 up to date"
    a = analysis(home)
    assert a["version"] == sessions.analysis.VERSION
    assert phases(home) == ["none", "task:start", "task:plan"]
    first = a["segments"][0]
    assert first["turns"] == 2
    assert first["tokens"] == {"input": 20, "output": 20, "cache_read": 2000, "cache_write": 200}
    assert first["context"] == {"avg": 1110, "max": 1110}
    assert first["calls"] == 2
    assert first["errors"] == 0
    assert first["tool_turns"] == 2
    assert first["parallel_turns"] == 0
    assert sum(s["usd"] for s in a["segments"]) == pytest.approx(2.0)
    assert first["usd"] == pytest.approx(1.0)


def test_step_reads_and_skill_calls_change_phase(home, capsys):
    log = (Log().prompt()
           .call("Read", {"file_path": "C:\\Users\\u\\.claude\\skills\\flow\\steps\\spec.md"})
           .bash("cat ~/.claude/skills/code-review/reviews/standards.md")
           .call("Skill", {"skill": "grilling"})
           .bash("ls")
           .call("Read", {"file_path": "/repo/docs/steps/notes.md"})
           .bash("ls"))
    save(home, log)
    report(home, capsys, "grilling")
    assert phases(home) == ["none", "flow:spec", "code-review:standards", "grilling:start"]


def test_parallel_calls_and_errors(home, capsys):
    log = (Log().prompt()
           .bash("ls", msg_id="m1", usage=usage(1, 1, 1, 1))
           .bash("pwd", msg_id="m1", is_error=True)
           .call("Skill", {"skill": "task"}))
    save(home, log)
    report(home, capsys, "task")
    first = analysis(home)["segments"][0]
    assert (first["turns"], first["calls"], first["errors"], first["tool_turns"], first["parallel_turns"]) == (1, 3, 1, 2, 1)


def test_no_cost_keeps_weights(home, capsys):
    log = skill_session()
    log.records = [r for r in log.records if r.get("type") != "cost-state"]
    save(home, log)
    report(home, capsys, "task")
    for s in analysis(home)["segments"]:
        assert s["usd"] is None
        assert s["weight"] > 0


def test_only_sessions_of_the_skill_in_the_window_count(home, capsys):
    save(home, skill_session())
    save(home, Log(sid="s-2").prompt().bash("ls"))
    assert report(home, capsys, "task")[2].strip() == "1 sessions: 2 analysed, 0 up to date"
    assert report(home, capsys, "flow")[2].strip() == "0 sessions: 0 analysed, 2 up to date"
    assert report(home, capsys, "task", "--since", "2026-11-15")[2].strip() == "0 sessions: 0 analysed, 0 up to date"
    assert report(home, capsys, "task", "--until", "2026-11-13")[2].strip() == "0 sessions: 0 analysed, 0 up to date"


def test_sessions_outside_the_window_are_not_analysed(home, capsys):
    save(home, skill_session())
    assert report(home, capsys, "task", "--since", "2026-11-15")[2].strip() == "0 sessions: 0 analysed, 0 up to date"
    assert "analysis" not in yaml.safe_load(session_file(home).read_text())
    assert report(home, capsys, "task", "--since", "2026-11-14")[2].strip() == "1 sessions: 1 analysed, 0 up to date"


def test_new_session_is_read_once(home, capsys, monkeypatch):
    save(home, skill_session())
    reads = []
    real = sessions.session_records
    monkeypatch.setattr(sessions, "session_records", lambda logs: reads.append(logs) or real(logs))
    assert report(home, capsys, "task")[2].strip() == "1 sessions: 1 analysed, 0 up to date"
    assert len(reads) == 1
    assert phases(home) == ["none", "task:start", "task:plan"]


def test_fresh_file_untouched(home, capsys):
    save(home, skill_session())
    report(home, capsys, "task")
    before = session_file(home).stat().st_mtime_ns, session_file(home).read_text()
    assert report(home, capsys, "task")[2].strip() == "1 sessions: 0 analysed, 1 up to date"
    assert (session_file(home).stat().st_mtime_ns, session_file(home).read_text()) == before


def test_stale_file_rewritten(home, capsys):
    log = save(home, skill_session())
    run(capsys, "--config", str(write_config(home)), "extract", str(log))
    assert "analysis" not in yaml.safe_load(session_file(home).read_text())
    assert report(home, capsys, "task")[2].strip() == "1 sessions: 1 analysed, 0 up to date"
    assert phases(home)[-1] == "task:plan"

    t = log.stat().st_mtime + 10
    os.utime(log, (t, t))
    assert report(home, capsys, "task")[2].strip() == "1 sessions: 1 analysed, 0 up to date"

    d = yaml.safe_load(session_file(home).read_text())
    d["analysis"]["version"] = 0
    mtime = session_file(home).stat().st_mtime
    session_file(home).write_text(yaml.safe_dump(d))
    os.utime(session_file(home), (mtime, mtime))
    assert report(home, capsys, "task")[2].strip() == "1 sessions: 1 analysed, 0 up to date"
    assert analysis(home)["version"] == sessions.analysis.VERSION


def test_extract_writes_no_analysis(home, capsys, monkeypatch):
    log = save(home, skill_session())
    run(capsys, "--config", str(write_config(home)), "extract", "--projects", str(home / "projects"))
    assert "analysis" not in yaml.safe_load(session_file(home).read_text())
    session_file(home).unlink()
    monkeypatch.setattr(sys, "stdin", io.StringIO(f'{{"transcript_path": "{log.as_posix()}"}}'))
    run(capsys, "--config", str(write_config(home)), "extract", "--hook", "--projects", str(home / "projects"))
    assert "analysis" not in yaml.safe_load(session_file(home).read_text())


def phases_of(home, capsys, log, skill="task", **extra):
    save(home, log)
    report(home, capsys, skill, **extra)
    return [s["phase"] for s in analysis(home, log.sid)["segments"]]


def test_typed_command_phases(home, capsys):
    step = Log(sid="a").command("task", "my-slug decide", skill=True).bash("ls")
    assert phases_of(home, capsys, step) == ["task:decide"]
    free = Log(sid="b").command("task", "my-slug look at the PR comments", skill=True).bash("ls")
    assert phases_of(home, capsys, free) == ["task:adhoc"]
    boot = (Log(sid="c").command("clear").command("task", "my-slug", skill=True).bash("ls")
            .call("Read", {"file_path": TASK_STEP}).bash("ls"))
    assert phases_of(home, capsys, boot) == ["task:boot", "task:plan"]
    no_step = Log(sid="d").prompt().bash("ls").command("task", "my-slug", skill=True).bash("ls").bash("pwd")
    assert phases_of(home, capsys, no_step) == ["none", "task:no-step"]
    not_skill = Log(sid="e").command("task", "my-slug decide").bash("ls")
    assert phases_of(home, capsys, not_skill) == ["none"]
    plugin = Log(sid="f").command("mp:grill", "", skill=True).bash("ls")
    assert phases_of(home, capsys, plugin, skill="mp:grill") == ["mp:grill:no-step"]


def test_config_steps_name_a_phase(home, capsys):
    log = Log(sid="a").command("task", "my-slug build", skill=True).bash("ls")
    assert phases_of(home, capsys, log) == ["task:adhoc"]
    log = Log(sid="b").command("task", "my-slug build", skill=True).bash("ls")
    assert phases_of(home, capsys, log, steps={"task": ["build"]}) == ["task:build"]


def text_turn(log, text="done", msg_id="t1"):
    return log.record(type="assistant", message={"id": msg_id, "role": "assistant", "usage": usage(1, 1, 1, 1),
                                                 "content": [{"type": "text", "text": text}]})


def test_turn_kinds(home, capsys):
    u = usage(1, 1, 1, 1)
    log = (Log().prompt()
           .call("Read", {"file_path": "/home/u/.claude/skills/task/SKILL.md"}, usage=u)
           .bash("python3 ~/.claude/skills/task/scripts/task.py t journal --text x", usage=u)
           .bash("git -C /home/u/home commit -m x", usage=u)
           .bash("git -C /home/u/home/tasks/t/repos/r commit -m x", usage=u)
           .call("Agent", {"prompt": "look"}, usage=u)
           .call("AskUserQuestion", {"questions": []}, usage=u)
           .bash("gh pr view 1", usage=u)
           .bash("pytest -q", usage=u)
           .bash("uv run python -m pytest scripts/test_task.py", usage=u)
           .bash("python scripts/model.py", usage=u)
           .call("Edit", {"file_path": "/repo/a.py"}, usage=u)
           .call("Grep", {"pattern": "x"}, usage=u)
           .bash("echo hi", usage=u)
           .call("TodoWrite", {"todos": []}, usage=u)
           .call("mcp__aha__add_comment", {"body": "x"}, usage=u)
           .call("mcp__claude-in-chrome__navigate", {"url": "x"}, usage=u)
           .call("Read", {"file_path": "/repo/skills/unknown/README.md"}, usage=u)
           .call("Read", {"file_path": "/home/u/.claude/skills/task/SKILL.md"}, msg_id="p", usage=u)
           .bash("pytest", msg_id="p"))
    text_turn(log).record(type="cost-state", startTime=1, totalCostUSD=1.5)
    save(home, log)
    report(home, capsys, "task", bookkeeping_repos=["/home/u/home"], outbound_tools=["aha"])
    seg = analysis(home)["segments"][0]
    assert {k: v["turns"] for k, v in seg["kinds"].items()} == {
        "skill-doc": 2, "bookkeeping": 2, "agent": 1, "ask-user": 1, "outbound": 2, "build-test": 2, "edit": 2,
        "explore": 2, "other-shell": 2, "other-tool": 2, "text-only": 1}
    assert sum(v["usd"] for v in seg["kinds"].values()) == pytest.approx(1.5)
    assert seg["scripts"] == {"task.py": 1}


def test_doc_reads(home, capsys):
    (home / "skills" / "flow" / "reference").mkdir(parents=True)
    log = (Log().prompt()
           .call("Read", {"file_path": "/home/u/.claude/skills/task/SKILL.md"})
           .call("Read", {"file_path": "C:\\Users\\u\\.claude\\skills\\task\\SKILL.md"})
           .bash("cat ~/.claude/skills/flow/reference/approvals.md")
           .call("Read", {"file_path": TASK_STEP})
           .call("Read", {"file_path": "/c/projects/skills/skills/task/SKILL.md"})
           .bash("python3 ~/.claude/skills/task/scripts/task.py t sync"))
    save(home, log)
    report(home, capsys, "task")
    assert analysis(home)["doc_reads"] == {"task/SKILL.md": 3, "flow/reference/approvals.md": 1,
                                           "task/steps/plan.md": 1}


def test_agent_cost_in_its_segment(home, capsys):
    u = usage(0, 0, 0, 1000)
    Log().prompt().bash("ls", usage=u).write(home / "projects" / "-p" / SID / "subagents" / "agent-a1.jsonl")
    log = (Log().prompt()
           .bash("ls", usage=u)
           .call("Skill", {"skill": "task"})
           .call("Agent", {"prompt": "review"}, usage=u))
    log.records[-1]["toolUseResult"] = {"agentId": "a1"}
    log.record(type="cost-state", startTime=1, totalCostUSD=3.0)
    save(home, log)
    report(home, capsys, "task")
    none, start = analysis(home)["segments"]
    assert (none["agents"], none["agent_usd"], none["usd"]) == (0, 0.0, pytest.approx(1.0))
    assert (start["agents"], start["agent_usd"], start["usd"]) == (1, pytest.approx(1.0), pytest.approx(1.0))


def test_waits_and_long_turns(home, capsys):
    log = (Log().prompt()
           .bash("ls")
           .record(type="system", subtype="turn_duration", durationMs=700000)
           .prompt("next")
           .bash("ls")
           .record(type="system", subtype="turn_duration", durationMs=1000)
           .call("Skill", {"skill": "task"}))
    log.minute += 40
    log.prompt("after lunch").bash("ls")
    save(home, log)
    report(home, capsys, "task")
    none, start = analysis(home)["segments"]
    assert (none["human"], none["wait_s"], none["away"], none["active_s"], none["long_turns"]) == (2, 60, 0, 701, 1)
    assert (start["human"], start["wait_s"], start["away"]) == (1, 0, 1)
