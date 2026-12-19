"""Tests for task.py, through its CLI. Run: python -m pytest <skill-dir>/scripts -q"""
import argparse
import datetime
import os
import re
import sys

import pytest
import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import status  # noqa: E402
import task as task_cli  # noqa: E402
from test_status import ACS, D01, D02, MAIN_README, V01, obsolete_task, open_items, requirements, superseded, write  # noqa: E402
from lib import fakegh, fakegit  # noqa: E402  (on sys.path through task.py)

TODAY = datetime.date.today().isoformat()
# BRIEF-2 of the folder fixture: its one item and requirement, rooted at D-01
REQUIREMENTS = "- **AC-1** The build produces a template.\n  - AC-1.1 (D-01) a separate template exists"
# BRIEF-2 and BRIEF-4 of the folder fixture: D-01 is decided and no pending item is open
BRIEF_BODY = requirements(REQUIREMENTS) + open_items(status.NOTHING_OPEN)


@pytest.fixture
def folder(tmp_path):
    write(tmp_path, "acs.yaml", ACS)
    write(tmp_path, "decisions/D-01-source.yaml", D01)
    write(tmp_path, "validations/V-01-published.yaml", V01)
    write(tmp_path, "journal.yaml",
          "# journal\n\n- id: J-001\n  date: 2026-11-12\n  type: decision\n  text: x\n  refs: [D-01]\n")
    write(tmp_path, "pending.yaml", "# pending\n[]\n")
    return tmp_path


def run(root, *args):
    return task_cli.main([str(root)] + list(args))


def load(root, rel):
    return yaml.safe_load((root / rel).read_text(encoding="utf-8"))


def test_journal_appends_the_next_id_with_today(folder):
    assert run(folder, "journal", "--type", "decision", "--text", "Picked X", "--refs", "D-01") == 0
    notes = load(folder, "journal.yaml")
    assert [n["id"] for n in notes] == ["J-001", "J-002"]
    assert notes[1] == {"id": "J-002", "date": datetime.date.today(), "type": "decision", "text": "Picked X", "refs": ["D-01"]}
    assert (folder / "journal.yaml").read_text().startswith("# journal\n\n- id: J-001\n")


SESSION = "5c0f6c6c-5e54-4c0a-b8a4-f813f70451ca"


def test_journal_records_the_session_id(folder, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SESSION)
    assert run(folder, "journal", "--type", "note", "--text", "x") == 0
    assert list(load(folder, "journal.yaml")[-1].items())[-1] == ("session", SESSION)


def test_note_records_the_session_id(folder, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SESSION)
    assert run(folder, "new", "pending", "--with", "me", "--action", "A", "--note", "Asked") == 0
    note = load(folder, "journal.yaml")[-1]
    assert note["text"] == "Asked"
    assert list(note.items())[-1] == ("session", SESSION)


@pytest.mark.parametrize("value", [None, ""])
def test_journal_without_a_session_id_has_no_session(folder, monkeypatch, capsys, value):
    if value is not None:
        monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", value)
    assert run(folder, "journal", "--type", "note", "--text", "x") == 0
    assert "session" not in load(folder, "journal.yaml")[-1]
    assert "session" not in (folder / "journal.yaml").read_text(encoding="utf-8")
    assert capsys.readouterr().out.startswith("J-002 journal note\n")


def start_folder(tmp_path):
    """The folder as step 3 of start leaves it: a filled README and the three YAML lists empty."""
    root = tmp_path / "iac" / "2026-11-15-1430-metrics-base-image"
    write(root, "README.md", MAIN_README)
    for name in ("acs.yaml", "pending.yaml", "journal.yaml"):
        write(root, name, "[]\n")
    return root


def test_journal_takes_the_first_note_in_a_folder_made_by_start(tmp_path, capsys):
    root = start_folder(tmp_path)
    assert run(root, "journal", "--type", "note", "--text", "Task folder created.") == 0
    assert [n["id"] for n in load(root, "journal.yaml")] == ["J-001"]
    capsys.readouterr()
    assert status.main([str(root)]) == 0
    assert capsys.readouterr().out.rstrip().endswith("No failures.")


def test_journal_refuses_a_type_outside_the_set(tmp_path, capsys):
    root = start_folder(tmp_path)
    for kind in ("progress", "decided"):
        try:
            code = run(root, "journal", "--type", kind, "--text", "x")
        except SystemExit as exc:
            code = exc.code
        assert code == 2
        assert "invalid choice: '%s'" % kind in capsys.readouterr().err
    assert load(root, "journal.yaml") == []


def test_a_folder_without_acs_yaml_is_refused(tmp_path, capsys):
    root = start_folder(tmp_path)
    (root / "acs.yaml").unlink()
    assert run(root, "journal", "--type", "note", "--text", "x") == 2
    assert capsys.readouterr().out.startswith("Target: not a task - folder ")
    assert load(root, "journal.yaml") == []


@pytest.mark.parametrize("args, kind", [
    (("new", "decision", "x", "--title", "T", "--question", "Q", "--born-from", "D-01"), "decision"),
    (("validate", "V-01", "--status", "passed", "--evidence", "ok"), "validation"),
    (("new", "pending", "--with", "me", "--action", "A"), "note"),
    (("new", "pending", "--with", "me", "--action", "A", "--note-type", "outbound"), "outbound"),
])
def test_note_writes_the_journal_with_the_command_type(folder, args, kind):
    run(folder, *args, "--note", "Why it changed", "--note-refs", "D-01,AC-1")
    note = load(folder, "journal.yaml")[-1]
    assert note == {"id": "J-002", "date": datetime.date.today(), "type": kind, "text": "Why it changed",
                    "refs": ["D-01", "AC-1"]}


def test_note_on_a_spike_run_is_a_spike(folder):
    run(folder, "new", "validation", "probe", "--title", "T", "--how", "H", "--expected", "E", "--decides", "D-01")
    run(folder, "validate", "V-02", "--status", "passed", "--evidence", "ok", "--note", "Probed")
    assert load(folder, "journal.yaml")[-1]["type"] == "spike"


def test_a_refused_command_writes_no_note(folder, capsys):
    before = text(folder, "journal.yaml")
    assert run(folder, "decide", "D-01", "--decision", "Y", "--why", "Z", "--note", "Changed") == 1
    assert "ERROR" in capsys.readouterr().out
    assert text(folder, "journal.yaml") == before


def text(root, rel):
    return (root / rel).read_text(encoding="utf-8")


def test_new_pending_numbers_and_opens_the_item(folder):
    assert run(folder, "new", "pending", "--with", "ana,team", "--action", "Ask about the lock", "--refs", "D-01") == 0
    assert run(folder, "new", "pending", "--with", "me", "--action", "Second") == 0
    items = load(folder, "pending.yaml")
    assert [i["id"] for i in items] == ["P-1", "P-2"]
    assert items[0] == {"id": "P-1", "with": ["ana", "team"], "action": "Ask about the lock",
                        "refs": ["D-01"], "status": "open"}
    assert text(folder, "pending.yaml").startswith("# pending\n")


def test_new_follow_up_numbers_and_opens_the_item(folder):
    assert not (folder / "follow-ups.yaml").exists()
    assert run(folder, "new", "follow-up", "--text", "Split the archive", "--refs", "D-01,V-01") == 0
    assert run(folder, "new", "follow-up", "--text", "Export to CSV: too") == 0
    assert load(folder, "follow-ups.yaml") == [
        {"id": "FU-1", "text": "Split the archive", "refs": ["D-01", "V-01"], "status": "open", "closed": None},
        {"id": "FU-2", "text": "Export to CSV: too", "refs": [], "status": "open", "closed": None}]


@pytest.mark.parametrize("given", ["", "  \n"])
def test_new_follow_up_refuses_an_empty_text(folder, capsys, given):
    assert run(folder, "new", "follow-up", "--text", given) == 1
    assert "ERROR: a follow-up needs --text" in capsys.readouterr().out
    assert not (folder / "follow-ups.yaml").exists()


def test_new_decision_takes_the_next_id_and_links_to_its_parent(folder):
    assert run(folder, "new", "decision", "template-name", "--title", "Template name",
               "--question", "Which prefix?", "--born-from", "D-01", "--discuss-with", "team") == 0
    d = load(folder, "decisions/D-02-template-name.yaml")
    assert (d["id"], d["status"], str(d["date"]), d["born_from"], d["discuss_with"]) == \
        ("D-02", "open", TODAY, ["D-01"], ["team"])
    assert d["question"].strip() == "Which prefix?"


def test_new_decision_for_a_requirement_becomes_its_root(folder):
    write(folder, "acs.yaml", ACS + "    - id: AC-1.2\n      text: \"second thing\"\n      validations: [V-01]\n")
    assert run(folder, "new", "decision", "second", "--title", "Second", "--question", "How?",
               "--requirement", "AC-1.2") == 0
    reqs = load(folder, "acs.yaml")[0]["requirements"]
    assert reqs[0]["decision"] == "D-01" and reqs[1]["decision"] == "D-02"
    assert load(folder, "decisions/D-02-second.yaml")["born_from"] == []


TWO_REQS = ACS + "    - id: AC-1.2\n      text: \"second thing\"\n"


def test_new_decision_roots_several_requirements(folder):
    write(folder, "acs.yaml", TWO_REQS + "      validations: [V-01]\n"
          "    - id: AC-1.3\n      text: \"third thing\"\n      validations: [V-01]\n")
    assert run(folder, "new", "decision", "both", "--title", "Both", "--question", "How?",
               "--requirement", "AC-1.2,AC-1.3") == 0
    reqs = load(folder, "acs.yaml")[0]["requirements"]
    assert [r.get("decision") for r in reqs] == ["D-01", "D-02", "D-02"]


def test_new_validation_proves_several_requirements(folder):
    write(folder, "acs.yaml", TWO_REQS + "      decision: D-01\n")
    assert run(folder, "new", "validation", "both", "--title", "Both", "--how", "Look",
               "--expected", "Seen", "--requirement", "AC-1.1,AC-1.2") == 0
    reqs = load(folder, "acs.yaml")[0]["requirements"]
    assert [r["validations"] for r in reqs] == [["V-01", "V-02"], ["V-02"]]
    assert run(folder, "new", "validation", "again", "--title", "Again", "--how", "Look",
               "--expected", "Seen", "--requirement", "AC-1.2,AC-1.2") == 0
    assert load(folder, "acs.yaml")[0]["requirements"][1]["validations"] == ["V-02", "V-03"]


def test_new_validation_extends_a_block_list(folder):
    write(folder, "acs.yaml", ACS.replace("validations: [V-01]", "validations:\n        - V-01"))
    assert "        - V-01\n" in text(folder, "acs.yaml")
    assert run(folder, "new", "validation", "more", "--title", "More", "--how", "Look",
               "--expected", "Seen", "--requirement", "AC-1.1") == 0
    assert load(folder, "acs.yaml")[0]["requirements"][0]["validations"] == ["V-01", "V-02"]


@pytest.mark.parametrize("kind", ["decision", "validation"])
def test_unknown_requirement_writes_nothing(folder, capsys, kind):
    write(folder, "acs.yaml", TWO_REQS)
    before = text(folder, "acs.yaml")
    extra = ["--question", "How?"] if kind == "decision" else ["--how", "Look", "--expected", "Seen"]
    assert run(folder, "new", kind, "x", "--title", "X", *extra, "--requirement", "AC-1.2,AC-9.9") == 1
    assert "requirement AC-9.9 is not defined in acs.yaml" in capsys.readouterr().out
    assert text(folder, "acs.yaml") == before
    assert not list(folder.glob("decisions/D-02-*")) and not list(folder.glob("validations/V-02-*"))


def test_spike_with_requirement_is_refused(folder, capsys):
    write(folder, "decisions/D-02-name.yaml", D02)
    assert run(folder, "new", "validation", "lock", "--title", "Lock", "--how", "Try", "--expected", "Fails",
               "--decides", "D-02", "--requirement", "AC-1.1") == 1
    assert "a spike proves no requirement" in capsys.readouterr().out
    assert not list(folder.glob("validations/V-02-*"))


def test_router_names_requirement_lists():
    rows = router_section("Writing the files")
    for command in ("new decision", "new validation"):
        row = next(line for line in rows.splitlines() if "task.py <task> %s " % command in line)
        assert "--requirement AC-1.1,AC-2.1" in row, "the router's `%s` row shows no requirement list" % command


def test_new_validation_with_decides_is_a_spike(folder):
    write(folder, "decisions/D-02-name.yaml", D02)
    assert run(folder, "new", "validation", "lock", "--title", "Lock holds", "--how", "Try two clones",
               "--expected", "Second push fails", "--where", "clone", "--decides", "D-02") == 0
    v = load(folder, "validations/V-02-lock.yaml")
    assert (v["id"], v["status"], v["decides"], v["where"]) == ("V-02", "pending", ["D-02"], "clone")


def test_decide_records_status_date_and_reason(folder):
    write(folder, "decisions/D-02-name.yaml", D02)
    assert run(folder, "decide", "D-02", "--decision", "Prefix tpl-", "--why", "- Matches the fleet.") == 0
    d = load(folder, "decisions/D-02-name.yaml")
    assert (d["status"], str(d["date"])) == ("decided", TODAY)
    assert d["decision"].strip() == "Prefix tpl-" and d["why"].strip() == "- Matches the fleet."
    assert d["question"].strip() == "Which prefix?"


def test_decide_proposed_needs_no_reason_but_decided_does(folder):
    write(folder, "decisions/D-02-name.yaml", D02)
    before = text(folder, "decisions/D-02-name.yaml")
    assert run(folder, "decide", "D-02", "--decision", "Prefix tpl-") == 1
    assert text(folder, "decisions/D-02-name.yaml") == before
    assert run(folder, "decide", "D-02", "--decision", "Prefix tpl-", "--proposed") == 0
    assert load(folder, "decisions/D-02-name.yaml")["status"] == "proposed"


def test_supersede_links_both_decisions(folder):
    write(folder, "decisions/D-02-name.yaml", D02)
    run(folder, "decide", "D-02", "--decision", "Prefix tpl-", "--why", "- ok")
    run(folder, "new", "decision", "name-v2", "--title", "Name v2", "--question", "Again?", "--born-from", "D-01")
    assert run(folder, "supersede", "D-02", "D-03") == 0
    old, new = load(folder, "decisions/D-02-name.yaml"), load(folder, "decisions/D-03-name-v2.yaml")
    assert (old["status"], old["superseded_by"], new["supersedes"]) == ("superseded", "D-03", "D-02")
    assert str(old["date"]) == TODAY


def test_supersede_without_a_decision_points_at_drop(folder, capsys):
    write(folder, "decisions/D-02-name.yaml", D02)
    run(folder, "new", "decision", "name-v2", "--title", "Name v2", "--question", "Again?", "--born-from", "D-01")
    capsys.readouterr()
    assert run(folder, "supersede", "D-02", "D-03") == 1
    assert "ERROR: D-02 has no decision to supersede; drop it with `task.py drop`" in capsys.readouterr().out


def test_drop_records_status_date_and_reason(folder):
    write(folder, "decisions/D-02-name.yaml", D02)
    before = text(folder, "decisions/D-02-name.yaml")
    assert run(folder, "drop", "D-02", "--why", "- The name comes from the fleet now.") == 0
    d = load(folder, "decisions/D-02-name.yaml")
    assert (d["status"], str(d["date"])) == ("dropped", TODAY)
    assert d["why"].strip() == "- The name comes from the fleet now."
    kept = [l for l in before.splitlines() if not l.startswith(("status:", "date:", "why:"))]
    assert [l for l in text(folder, "decisions/D-02-name.yaml").splitlines() if l in kept] == kept
    run(folder, "new", "decision", "lock", "--title", "Lock", "--question", "Lock?", "--born-from", "D-01")
    run(folder, "decide", "D-03", "--decision", "Lock it", "--why", "- Safe.")
    assert run(folder, "drop", "D-03", "--why", "- No lock needed.") == 0
    d = load(folder, "decisions/D-03-lock.yaml")
    assert (d["status"], d["why"].strip(), d["decision"].strip()) == ("dropped", "- No lock needed.", "Lock it")


@pytest.mark.parametrize("state", ["superseded", "dropped"])
def test_drop_refuses_a_superseded_or_dropped_decision(folder, capsys, state):
    write(folder, "decisions/D-02-name.yaml", D02.replace("status: open", "status: %s" % state))
    before = text(folder, "decisions/D-02-name.yaml")
    assert run(folder, "drop", "D-02", "--why", "- x") == 1
    assert "ERROR: D-02 is already %s" % state in capsys.readouterr().out
    assert text(folder, "decisions/D-02-name.yaml") == before


def test_drop_refuses_while_a_child_is_active(folder, capsys):
    write(folder, "decisions/D-02-name.yaml", D02)
    write(folder, "decisions/D-03-gone.yaml", D02.replace("D-02", "D-03").replace("status: open", "status: dropped"))
    before = text(folder, "decisions/D-01-source.yaml")
    assert run(folder, "drop", "D-01", "--why", "- x") == 1
    assert "ERROR: D-01 has active children D-02; drop or re-parent them first" in capsys.readouterr().out
    assert text(folder, "decisions/D-01-source.yaml") == before


def test_drop_refuses_an_unknown_decision(folder, capsys):
    assert run(folder, "drop", "D-09", "--why", "- x") == 1
    assert "ERROR: D-09 is not defined in decisions/" in capsys.readouterr().out


def test_validate_records_the_run(folder):
    write(folder, "validations/evidence/shot.png", "png")
    assert run(folder, "validate", "V-01", "--status", "passed", "--evidence", "Seen in vCenter.",
               "--attach", "shot.png") == 0
    v = load(folder, "validations/V-01-published.yaml")
    assert (v["status"], str(v["date"]), v["attachments"]) == ("passed", TODAY, ["shot.png"])
    assert v["evidence"].strip() == "Seen in vCenter."


def test_validate_passed_without_evidence_is_refused(folder):
    before = text(folder, "validations/V-01-published.yaml")
    assert run(folder, "validate", "V-01", "--status", "passed") == 1
    assert text(folder, "validations/V-01-published.yaml") == before


@pytest.mark.parametrize("prefix", ["validations/evidence/", "validations\\evidence\\"])
def test_validate_strips_the_evidence_folder_from_an_attachment(folder, prefix):
    write(folder, "validations/evidence/run.log", "ok")
    assert run(folder, "validate", "V-01", "--status", "passed", "--evidence", "Seen.",
               "--attach", prefix + "run.log") == 0
    assert load(folder, "validations/V-01-published.yaml")["attachments"] == ["run.log"]


def test_validate_refuses_an_attachment_missing_from_evidence(folder, capsys):
    write(folder, "validations/evidence/run.log", "ok")
    before = text(folder, "validations/V-01-published.yaml")
    assert run(folder, "validate", "V-01", "--status", "passed", "--evidence", "Seen.",
               "--attach", "run.log", "--attach", "validations/evidence/gone.md") == 1
    assert "ERROR: attachment gone.md is not in validations/evidence/; write it there first" in capsys.readouterr().out
    assert text(folder, "validations/V-01-published.yaml") == before


@pytest.mark.parametrize("given, shown", [("sub/x.md", "sub/x.md"), ("../x.md", "../x.md"),
                                          ("validations\\evidence\\sub\\x.md", "sub\\x.md")])
def test_validate_refuses_an_attachment_with_a_path(folder, capsys, given, shown):
    write(folder, "validations/evidence/sub/x.md", "ok")
    write(folder, "validations/x.md", "ok")
    before = text(folder, "validations/V-01-published.yaml")
    assert run(folder, "validate", "V-01", "--status", "passed", "--evidence", "Seen.", "--attach", given) == 1
    assert ("ERROR: attachment %s is not in validations/evidence/; write it there first" % shown
            in capsys.readouterr().out)
    assert text(folder, "validations/V-01-published.yaml") == before


def judge_reply(block):
    return "I read D-01 and the spec.\n\n```yaml\njudge:\n  verdict: pass\n  reason: \"old\"\n  signals: []\n" \
           "  notes: []\n```\n\nFinal answer:\n\n```yaml\n%s```\n" % block


def judge(root, block, *extra):
    return run(root, "judge", "--stop", "spec", "--target", "F1.1-csv", "--answer", judge_reply(block), *extra)


def test_judge_records_a_valid_verdict(folder, capsys):
    block = ("judge:\n  verdict: pass-with-notes\n  reason: \"Follows D-01: stays in scope\"\n  signals: []\n"
             "  notes:\n    - \"AC2 should name the exit code\"\n")
    assert judge(folder, block) == 0
    assert judge(folder, block.replace("pass-with-notes", "escalate").replace("signals: []", "signals: [doubt]")) == 0
    entries = load(folder, "judge.yaml")
    assert [e["id"] for e in entries] == ["JV-001", "JV-002"]
    assert entries[0] == {"id": "JV-001", "date": datetime.date.today(), "stop": "spec", "target": "F1.1-csv",
                          "mode": "shadow", "model": "opus", "verdict": "pass-with-notes",
                          "reason": "Follows D-01: stays in scope", "signals": [],
                          "notes": ["AC2 should name the exit code"], "user_answer": None}
    assert (entries[1]["verdict"], entries[1]["signals"]) == ("escalate", ["doubt"])
    out = capsys.readouterr().out
    assert "JV-001 pass-with-notes · " in out and "JV-002 escalate · " in out


VALID = "judge:\n  verdict: pass\n  reason: \"Plain spec\"\n  signals: []\n  notes: []\n"
NOTED = VALID.replace("verdict: pass", "verdict: pass-with-notes").replace("notes: []", "notes: [\"n\"]")
ESCALATED = VALID.replace("verdict: pass", "verdict: escalate").replace("signals: []", "signals: [doubt]")


@pytest.fixture
def draw(monkeypatch):
    """Sets whether the next auto stops are drawn for the owner's sample."""
    module = sys.modules["task_autonomy"]
    return lambda drawn: monkeypatch.setattr(module, "drawn", lambda: drawn)


def test_judge_in_shadow_asks_the_user(folder, draw, capsys):
    draw(False)
    for block in (VALID, NOTED, ESCALATED):
        assert judge(folder, block) == 0
    out = capsys.readouterr().out.splitlines()
    assert [line for line in out if line.startswith("JV-")] == [
        "JV-001 pass · ask the user: shadow", "JV-002 pass-with-notes · ask the user: shadow",
        "JV-003 escalate · ask the user: shadow"]
    assert {e["mode"] for e in load(folder, "judge.yaml")} == {"shadow"}


def test_judge_in_auto_goes_on(folder, draw, capsys):
    run(folder, "autonomy", "--stop", "spec", "--mode", "auto")
    draw(False)
    assert judge(folder, VALID) == 0 and judge(folder, NOTED) == 0
    out = capsys.readouterr().out.splitlines()
    assert [line for line in out if line.startswith("JV-")] == [
        "JV-001 pass · go on: auto", "JV-002 pass-with-notes · go on: auto"]
    assert {e["mode"] for e in load(folder, "judge.yaml")} == {"auto"}


def test_judge_in_auto_asks_on_escalate_or_sample(folder, draw, capsys):
    run(folder, "autonomy", "--stop", "spec", "--mode", "auto")
    draw(False)
    assert judge(folder, ESCALATED) == 0
    draw(True)
    assert judge(folder, ESCALATED) == 0 and judge(folder, VALID) == 0 and judge(folder, NOTED) == 0
    out = capsys.readouterr().out.splitlines()
    assert [line for line in out if line.startswith("JV-")] == [
        "JV-001 escalate · ask the user: escalate", "JV-002 escalate · ask the user: escalate",
        "JV-003 pass · ask the user: sample", "JV-004 pass-with-notes · ask the user: sample"]
    assert {e["mode"] for e in load(folder, "judge.yaml")} == {"auto"}


def test_judge_records_the_category_model(folder):
    run(folder, "autonomy", "--stop", "spec", "--model", "sonnet")
    assert judge(folder, VALID) == 0
    run(folder, "autonomy", "--stop", "spec", "--model", "haiku")
    assert run(folder, "judge", "--stop", "close", "--target", "task", "--answer", judge_reply(VALID)) == 0
    assert judge(folder, VALID) == 0
    assert [e["model"] for e in load(folder, "judge.yaml")] == ["sonnet", "haiku", "haiku"]


@pytest.mark.parametrize("reply, fault", [
    ("No block at all.", "no `judge:` block"),
    ("```yaml\njudge:\n  verdict: [pass\n```\n", "not valid YAML"),
    ("```yaml\njudge: pass\n```\n", "`judge:` must hold a mapping"),
    ("```yaml\n" + VALID.replace("  notes: []\n", "") + "```\n", "missing notes"),
    ("```yaml\n" + VALID + "  extra: 1\n```\n", "unknown key extra"),
    ("```yaml\n" + VALID.replace("verdict: pass", "verdict: ok") + "```\n", "verdict ok is not one of"),
    ("```yaml\n" + VALID.replace("\"Plain spec\"", "\"\"") + "```\n", "reason must be a non-empty text"),
    ("```yaml\n" + VALID.replace("signals: []", "signals: [doubt]") + "```\n", "signals must be empty unless"),
    ("```yaml\n" + VALID.replace("verdict: pass", "verdict: escalate") + "```\n", "escalate names no signal"),
    ("```yaml\n" + VALID.replace("verdict: pass", "verdict: escalate").replace("[]", "[gut]", 1) + "```\n",
     "unknown signal gut"),
    ("```yaml\n" + VALID.replace("notes: []", "notes: [\"x\"]") + "```\n", "pass has notes"),
    ("```yaml\n" + VALID.replace("verdict: pass", "verdict: pass-with-notes") + "```\n", "pass-with-notes has no notes"),
    ("```yaml\n" + VALID.replace("notes: []", "notes: x") + "```\n", "notes must be a list of texts"),
])
def test_judge_refuses_a_malformed_answer(folder, capsys, reply, fault):
    assert run(folder, "judge", "--stop", "spec", "--target", "F1.1-csv", "--answer", reply) == 1
    out = capsys.readouterr().out
    assert out.startswith("ERROR: ") and fault in out, out
    assert "the stop goes to the user" in out
    assert not (folder / "judge.yaml").exists()


def test_judge_takes_the_last_judge_block(folder):
    assert judge(folder, VALID.replace("Plain spec", "the last one")) == 0
    assert load(folder, "judge.yaml")[0]["reason"] == "the last one"


def test_answer_records_agree_or_disagree(folder, capsys):
    assert judge(folder, VALID) == 0 and judge(folder, VALID) == 0
    assert run(folder, "answer", "JV-002", "--disagree", "--why", "AC3 needed the exit code") == 0
    entries = load(folder, "judge.yaml")
    assert (entries[1]["user_answer"], entries[1]["user_note"]) == ("disagree", "AC3 needed the exit code")
    assert entries[0]["user_answer"] is None and "user_note" not in entries[0]
    assert run(folder, "answer", "JV-002", "--disagree", "--why", "AC4 too") == 0
    assert load(folder, "judge.yaml")[1]["user_note"] == "AC4 too"
    assert run(folder, "answer", "JV-002", "--agree") == 0
    assert run(folder, "answer", "JV-001", "--agree") == 0
    entries = load(folder, "judge.yaml")
    assert [(e["user_answer"], "user_note" in e) for e in entries] == [("agree", False), ("agree", False)]
    assert "JV-002 disagree\n" in capsys.readouterr().out


@pytest.mark.parametrize("args, fault", [
    (("JV-009", "--agree"), "JV-009 is not defined in judge.yaml"),
    (("JV-001", "--disagree"), "--disagree needs --why"),
    (("JV-001", "--agree", "--why", "x"), "--agree takes none"),
])
def test_answer_refuses_unknown_id_or_missing_reason(folder, capsys, args, fault):
    assert judge(folder, VALID) == 0
    before = text(folder, "judge.yaml")
    assert run(folder, "answer", *args) == 1
    out = capsys.readouterr().out
    assert "ERROR: " in out and fault in out, out
    assert text(folder, "judge.yaml") == before


EXAMPLE_LINES = ["spec: shadow, opus", "build-ask: shadow, opus", "findings: shadow, sonnet",
                 "manual-checks: shadow, sonnet", "pr-open: shadow, sonnet", "feedback: shadow, sonnet",
                 "close: shadow, haiku"]


def autonomy_text(lines=EXAMPLE_LINES):
    """autonomy.yaml holding `lines`, each written as `task.py autonomy` prints it."""
    return "".join("%s: {mode: %s, model: %s}\n" % ((line.split(": ")[0],) + tuple(line.split(": ")[1].split(", ")))
                   for line in lines)


def test_autonomy_prints_each_category_and_its_file(folder, autonomy_file, capsys):
    assert run(folder, "autonomy") == 0
    out = capsys.readouterr().out.splitlines()
    assert out[:8] == ["from autonomy.example.yaml: no autonomy.yaml yet"] + EXAMPLE_LINES
    autonomy_file.write_text(autonomy_text(EXAMPLE_LINES[:-1] + ["close: auto, haiku"]), encoding="utf-8")
    assert run(folder, "autonomy") == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "from autonomy.yaml" and out[7] == "close: auto, haiku"


def test_autonomy_flips_one_field(folder, autonomy_file, capsys):
    assert run(folder, "autonomy", "--stop", "findings", "--mode", "auto") == 0
    assert capsys.readouterr().out.splitlines()[0] == "findings mode: shadow -> auto"
    assert run(folder, "autonomy", "--stop", "findings", "--model", "opus") == 0
    assert capsys.readouterr().out.splitlines()[0] == "findings model: sonnet -> opus"
    flipped = yaml.safe_load(autonomy_file.read_text(encoding="utf-8"))
    expected = {line.split(": ")[0]: dict(zip(("mode", "model"), line.split(": ")[1].split(", ")))
                for line in EXAMPLE_LINES}
    expected["findings"] = {"mode": "auto", "model": "opus"}
    assert flipped == expected
    assert autonomy_file.read_text(encoding="utf-8").startswith("# "), "the example's comment is kept"


@pytest.mark.parametrize("args, fault", [
    (("--stop", "deploy", "--mode", "auto"), "unknown category deploy"),
    (("--stop", "spec", "--mode", "always"), "mode always is not one of shadow, auto"),
    (("--stop", "spec", "--model", "gpt"), "model gpt is not one of opus, sonnet, haiku"),
    (("--stop", "spec"), "--stop needs --mode or --model"),
    (("--mode", "auto"), "--stop needs --mode or --model"),
])
def test_autonomy_refuses_an_unknown_value(folder, autonomy_file, capsys, args, fault):
    assert run(folder, "autonomy", *args) == 1
    out = capsys.readouterr().out
    assert out.startswith("ERROR: ") and fault in out, out
    assert not autonomy_file.exists()


@pytest.mark.parametrize("text, fault", [
    (autonomy_text(EXAMPLE_LINES[:-1]), "misses category close"),
    (autonomy_text(EXAMPLE_LINES + ["deploy: auto, opus"]), "unknown category deploy"),
    (autonomy_text(["spec: never, opus"] + EXAMPLE_LINES[1:]), "spec: mode never is not one of shadow, auto"),
    (autonomy_text(EXAMPLE_LINES[:-1] + ["close: shadow, gpt"]), "close: model gpt is not one of opus, sonnet, haiku"),
    ("spec: {mode: [\n", "not valid YAML"),
])
def test_autonomy_refuses_a_broken_file(folder, autonomy_file, capsys, text, fault):
    autonomy_file.write_text(text, encoding="utf-8")
    before = autonomy_file.read_text(encoding="utf-8")
    for args in (("autonomy",), ("autonomy", "--stop", "spec", "--mode", "auto"),
                 ("judge", "--stop", "spec", "--target", "F1.1-csv", "--answer", judge_reply(VALID))):
        assert run(folder, *args) == 1
        out = capsys.readouterr().out
        assert out.startswith("ERROR: ") and fault in out, out
    assert "the stop goes to the user" in out
    assert autonomy_file.read_text(encoding="utf-8") == before
    assert not (folder / "judge.yaml").exists()


def test_close_stamps_the_pending_item(folder):
    run(folder, "new", "pending", "--with", "ana", "--action", "Ask")
    assert run(folder, "close", "P-1", "--link", "https://example.com/c/1") == 0
    p = load(folder, "pending.yaml")[0]
    assert (p["status"], str(p["closed"]), p["link"]) == ("done", TODAY, "https://example.com/c/1")


def test_close_stamps_the_follow_up(folder):
    run(folder, "new", "pending", "--with", "ana", "--action", "Ask")
    for name in ("First", "Second", "Third"):
        run(folder, "new", "follow-up", "--text", name)
    pending = text(folder, "pending.yaml")
    assert run(folder, "close", "FU-1", "--link", "https://example.com/c/1") == 0
    assert run(folder, "close", "FU-2", "--status", "dropped") == 0
    first, second, third = load(folder, "follow-ups.yaml")
    assert (first["status"], str(first["closed"]), first["link"]) == ("done", TODAY, "https://example.com/c/1")
    assert (second["status"], str(second["closed"])) == ("dropped", TODAY) and "link" not in second
    assert (third["status"], third["closed"]) == ("open", None)
    assert text(folder, "pending.yaml") == pending


def test_close_refuses_an_unknown_or_closed_follow_up(folder, capsys):
    assert run(folder, "close", "FU-1") == 1
    assert "ERROR: FU-1 is not defined in follow-ups.yaml" in capsys.readouterr().out
    assert not (folder / "follow-ups.yaml").exists()
    run(folder, "new", "follow-up", "--text", "First")
    run(folder, "close", "FU-1")
    before = text(folder, "follow-ups.yaml")
    capsys.readouterr()
    assert run(folder, "close", "FU-1", "--status", "dropped") == 1
    assert "ERROR: FU-1 is already done" in capsys.readouterr().out
    assert text(folder, "follow-ups.yaml") == before


def test_defer_turns_a_pending_item_into_a_follow_up(folder, capsys):
    run(folder, "new", "follow-up", "--text", "First")
    run(folder, "new", "pending", "--with", "ana", "--action", "Split the archive", "--refs", "D-01,V-01")
    run(folder, "new", "pending", "--with", "me", "--action", "Stays")
    capsys.readouterr()
    assert run(folder, "defer", "P-1") == 0
    assert "P-1 dropped, deferred to FU-2" in capsys.readouterr().out
    deferred, other = load(folder, "pending.yaml")
    assert (deferred["status"], str(deferred["closed"]), deferred["deferred_to"]) == ("dropped", TODAY, "FU-2")
    assert deferred["with"] == ["ana"] and other["status"] == "open"
    assert load(folder, "follow-ups.yaml")[1] == {
        "id": "FU-2", "text": "Split the archive", "refs": ["D-01", "V-01"], "status": "open", "closed": None}


@pytest.mark.parametrize("ident, error", [
    ("P-9", "P-9 is not defined in pending.yaml"),
    ("P-1", "P-1 is already done"),
    ("FU-1", "FU-1 is not a P-n"),
    ("D-01", "D-01 is not a P-n"),
])
def test_defer_refuses_what_is_not_an_open_pending_item(folder, capsys, ident, error):
    run(folder, "new", "pending", "--with", "ana", "--action", "Ask")
    run(folder, "close", "P-1")
    run(folder, "new", "follow-up", "--text", "First")
    before = text(folder, "pending.yaml"), text(folder, "follow-ups.yaml")
    capsys.readouterr()
    assert run(folder, "defer", ident) == 1
    assert "ERROR: " + error in capsys.readouterr().out
    assert (text(folder, "pending.yaml"), text(folder, "follow-ups.yaml")) == before


@pytest.mark.parametrize("action", ["", "  action: ''\n", "  action: '  '\n"])
def test_defer_refuses_a_pending_item_with_no_action(folder, capsys, action):
    run(folder, "new", "follow-up", "--text", "First")
    (folder / "pending.yaml").write_text("- id: P-1\n  with: [ana]\n%s  refs: []\n  status: open\n" % action,
                                         encoding="utf-8")
    before = text(folder, "pending.yaml"), text(folder, "follow-ups.yaml")
    capsys.readouterr()
    assert run(folder, "defer", "P-1") == 1
    assert "ERROR: P-1 has no 'action' to defer" in capsys.readouterr().out
    assert (text(folder, "pending.yaml"), text(folder, "follow-ups.yaml")) == before


def test_close_refuses_an_id_of_another_kind(folder, capsys):
    before = text(folder, "pending.yaml")
    assert run(folder, "close", "D-01") == 1
    assert "ERROR: D-01 is neither a P-n nor an FU-n" in capsys.readouterr().out
    assert text(folder, "pending.yaml") == before


def test_consolidate_stamps_the_date_and_the_sources(folder):
    write(folder, "context/now.md", "---\ncode: NOW\n---\n\n## NOW-1 Today\n")
    write(folder, "brief.md", "---\ndate: 2026-01-01   # last consolidation\n---\n# Brief\n" + BRIEF_BODY)
    assert run(folder, "consolidate") == 0
    digest = status.sources_digest(str(folder))
    expected = ("---\ndate: %s   # last consolidation\nsources:\n  context: \"%s\"\n  acs: \"%s\"\n"
                "  decisions: \"%s\"\n---\n# Brief\n" % (TODAY, digest["context"], digest["acs"], digest["decisions"])
                + BRIEF_BODY)
    assert text(folder, "brief.md") == expected
    assert run(folder, "consolidate") == 0
    assert text(folder, "brief.md") == expected


def test_consolidate_replaces_an_old_sources_map(folder):
    write(folder, "brief.md", "---\ncode: BRIEF\ndate: 2026-01-01\nsources:\n  context: \"aaaaaaaaaaaa\"\n  acs: \"bbbbbbbbbbbb\"\ntitle: b\n---\n# Brief\n" + BRIEF_BODY)
    assert run(folder, "consolidate") == 0
    head = yaml.safe_load(text(folder, "brief.md").split("---\n")[1])
    assert head["sources"] == status.sources_digest(str(folder))
    assert head["title"] == "b" and head["code"] == "BRIEF"


def test_consolidate_quotes_a_hash_made_only_of_digits(folder, monkeypatch):
    write(folder, "brief.md", "---\ndate: 2026-01-01\n---\n# Brief\n" + BRIEF_BODY)
    monkeypatch.setattr(status, "sources_digest", lambda root: {g: "012345678901" for g in status.SOURCE_GROUPS})
    assert run(folder, "consolidate") == 0
    assert yaml.safe_load(text(folder, "brief.md").split("---\n")[1])["sources"]["acs"] == "012345678901"


# ---------------------------------------------------------------- sync and state machines

def test_sync_writes_the_status_of_every_requirement_and_item(folder):
    write(folder, "acs.yaml", "# outcomes\n" + ACS.replace("      status: decided\n", "").replace("  status: decided\n", ""))
    assert run(folder, "sync") == 0
    acs = load(folder, "acs.yaml")
    assert acs[0]["status"] == "decided" and acs[0]["requirements"][0]["status"] == "decided"
    assert text(folder, "acs.yaml").startswith("# outcomes\n")
    assert run(folder, "sync") == 0
    assert load(folder, "acs.yaml") == acs


def test_sync_overwrites_a_status_edited_by_hand(folder):
    write(folder, "acs.yaml", ACS.replace("      status: decided", "      status: concluded"))
    assert run(folder, "sync") == 0
    assert load(folder, "acs.yaml")[0]["requirements"][0]["status"] == "decided"


def test_sync_leaves_a_dropped_item_alone(folder):
    write(folder, "acs.yaml", ACS + "\n- id: X-1\n  text: extra\n  status: dropped\n  requirements: []\n")
    assert run(folder, "sync") == 0
    assert load(folder, "acs.yaml")[1]["status"] == "dropped"


def test_commands_keep_the_stored_status_in_step(folder):
    assert run(folder, "new", "decision", "child", "--title", "Child", "--question", "Q?", "--born-from", "D-01") == 0
    acs = load(folder, "acs.yaml")
    assert acs[0]["requirements"][0]["status"] == "deciding" and acs[0]["status"] == "deciding"
    assert run(folder, "decide", "D-02", "--decision", "x", "--why", "y") == 0
    assert load(folder, "acs.yaml")[0]["requirements"][0]["status"] == "decided"
    assert run(folder, "validate", "V-01", "--status", "passed", "--evidence", "Seen.") == 0
    assert load(folder, "acs.yaml")[0]["status"] == "decided"      # needs_code and no feature yet


def test_sync_writes_the_roadmap_status(folder):
    write(folder, ".specs/features/F1.1-template/feature.yaml",
          "id: F1.1-template\ntitle: T\nsize: M\nstatus: building\nroadmap: F1.1\n")
    write(folder, ".specs/roadmap.yaml", "vision: x\nmilestones:\n  - id: M1\n    title: M\n    outcome: o\n"
          "    features:\n      - id: F1.1\n        title: Template\n        goal: g\n        done_when: d\n"
          "        blocked_by: []\n")
    assert run(folder, "sync") == 0
    road = load(folder, ".specs/roadmap.yaml")
    assert road["milestones"][0]["status"] == "building"
    assert road["milestones"][0]["features"][0]["status"] == "building"


def test_a_decided_decision_cannot_be_decided_again(folder):
    before = text(folder, "decisions/D-01-source.yaml")
    assert run(folder, "decide", "D-01", "--decision", "other", "--why", "z") == 1
    assert text(folder, "decisions/D-01-source.yaml") == before


def test_a_dropped_validation_cannot_be_run(folder):
    assert run(folder, "validate", "V-01", "--status", "dropped", "--evidence", "Gone.") == 0
    assert run(folder, "validate", "V-01", "--status", "passed", "--evidence", "Seen.") == 1
    assert load(folder, "validations/V-01-published.yaml")["status"] == "dropped"


def test_a_closed_pending_item_cannot_be_closed_again(folder):
    run(folder, "new", "pending", "--with", "ana", "--action", "Ask")
    assert run(folder, "close", "P-1") == 0
    assert run(folder, "close", "P-1", "--status", "dropped") == 1
    assert load(folder, "pending.yaml")[0]["status"] == "done"


def test_validate_replaces_attachments_written_as_an_unindented_list(folder):
    path = "validations/V-01-published.yaml"
    write(folder, "validations/evidence/new.png", "png")
    write(folder, path, text(folder, path) + "attachments:\n- old.png\n- older.png\n")
    assert run(folder, "validate", "V-01", "--status", "passed", "--evidence", "Seen.", "--attach", "new.png") == 0
    assert load(folder, path)["attachments"] == ["new.png"]


# ---------------------------------------------------------------- the brief consolidate writes

HAND = "---\ncode: BRIEF\ndate: 2026-11-12\n---\n\n# b\n" + requirements(REQUIREMENTS) + "\n## BRIEF-3 Path\n\nSteps.\n\n## BRIEF-4 Open items\n\n- A note by hand.\n"
BARE = HAND.replace(requirements(REQUIREMENTS), "\n## BRIEF-2 Target\n\nWhere it departs, by hand.\n")


def raw(root):
    return (root / "brief.md").read_bytes().decode("utf-8")


def body_of(brief):
    """A brief without its YAML header, which consolidate stamps."""
    return re.split(r"(?m)^---\r?\n", brief, maxsplit=2)[2]


def block_of(root, name="open-items"):
    """What block `name` holds after a consolidate."""
    assert run(root, "consolidate") == 0
    return re.search(r"<!-- task:generated %s -->\n(.*?)\n<!-- /task:generated -->" % name, text(root, "brief.md"), re.S).group(1)


def refused(root, capsys, brief):
    """The errors consolidate prints for this brief, which it leaves as it was, with no note either."""
    (root / "brief.md").write_bytes(brief.encode("utf-8"))
    notes = text(root, "journal.yaml")
    capsys.readouterr()
    assert run(root, "consolidate", "--note", "Brief written") == 1
    assert raw(root) == brief and text(root, "journal.yaml") == notes
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "ERROR: brief.md was not written:"
    return out[1:]


@pytest.mark.parametrize("nl", ["\n", "\r\n"])
def test_consolidate_stamps_and_writes_both_blocks(folder, nl):
    (folder / "brief.md").write_bytes(BARE.replace("\n", nl).encode("utf-8"))
    assert run(folder, "consolidate") == 0
    want = BARE.replace("## BRIEF-2 Target\n\n", "## BRIEF-2 Target\n\n<!-- task:generated requirements -->\n"
                        "- **AC-1** The build produces a template.\n  - AC-1.1 (D-01) a separate template exists\n"
                        "<!-- /task:generated -->\n\n")
    want = want.replace("## BRIEF-4 Open items\n\n", "## BRIEF-4 Open items\n\n<!-- task:generated open-items -->\n"
                        "None: no decision is open or proposed and no pending item is open.\n<!-- /task:generated -->\n\n")
    assert body_of(raw(folder)) == body_of(want).replace("\n", nl)
    assert raw(folder).count("\n") == raw(folder).count(nl)  # the stamped header too
    head = yaml.safe_load(raw(folder).split("---")[1])
    assert str(head["date"]) == TODAY and head["sources"] == status.sources_digest(str(folder))
    before = raw(folder)
    assert run(folder, "consolidate") == 0
    assert raw(folder) == before


def test_no_other_command_touches_the_brief(folder):
    old = HAND.replace("a separate template exists", "an older text")
    (folder / "brief.md").write_bytes(old.encode("utf-8"))
    for command in (["sync"],
                    ["journal", "--type", "note", "--text", "x"],
                    ["new", "pending", "--with", "PO", "--action", "Ask"],
                    ["new", "follow-up", "--text", "Later"],
                    ["new", "decision", "lock", "--title", "Lock", "--question", "Which?", "--born-from", "D-01",
                     "--discuss-with", "me"],
                    ["decide", "D-02", "--decision", "A lock", "--why", "Simple"],
                    ["drop", "D-02", "--why", "Gone"],
                    ["validate", "V-01", "--status", "passed", "--evidence", "Seen"],
                    ["close", "P-1"]):
        assert run(folder, *command) == 0, command
        assert raw(folder) == old, command


def test_open_items_block_follows_decisions_and_pending(folder):
    write(folder, "brief.md", HAND)
    assert run(folder, "new", "pending", "--with", "PO,me", "--action", "Ask for the snapshot") == 0
    assert block_of(folder) == "**PO**\n- P-1 (pending) Ask for the snapshot\n\n**me**\n- P-1 (pending) Ask for the snapshot"
    assert run(folder, "new", "decision", "lock", "--title", "Lock", "--question", "Which?",
               "--born-from", "D-01", "--discuss-with", "me") == 0
    assert run(folder, "new", "validation", "lock", "--title", "Lock holds", "--how", "Two clones",
               "--expected", "Second fails", "--decides", "D-02") == 0
    assert block_of(folder) == ("**PO**\n- P-1 (pending) Ask for the snapshot\n\n"
                                "**me**\n- D-02 (open) Lock - awaiting spike V-02\n- P-1 (pending) Ask for the snapshot")
    assert run(folder, "validate", "V-02", "--status", "passed", "--evidence", "Seen") == 0
    assert run(folder, "decide", "D-02", "--decision", "A file lock", "--why", "Spike V-02") == 0
    assert run(folder, "close", "P-1") == 0
    assert block_of(folder) == status.NOTHING_OPEN


def test_requirements_block_follows_acs(folder):
    write(folder, "brief.md", HAND)
    write(folder, "acs.yaml", ACS.replace("a separate template exists", "a template exists"))
    assert block_of(folder, "requirements") == REQUIREMENTS.replace("a separate template exists", "a template exists")


def test_consolidate_keeps_the_hand_text_byte_for_byte(folder):
    head = HAND.replace("\n", "\r\n").replace("Steps.", "Steps é não.  ") + "\r\n"
    tail = "\r\n\r\nNotes out of scope, no final newline"
    stale = "<!-- task:generated open-items -->\r\n**x**\r\n- D-09 (open) gone\r\n<!-- /task:generated -->"
    (folder / "brief.md").write_bytes((head + stale + tail).encode("utf-8"))
    assert run(folder, "consolidate") == 0
    assert body_of(raw(folder)) == body_of(head) + (
        "<!-- task:generated open-items -->\r\n%s\r\n<!-- /task:generated -->" % status.NOTHING_OPEN) + tail


def test_consolidate_writes_under_a_heading_at_the_end(folder):
    head = HAND.split("## BRIEF-4")[0]
    (folder / "brief.md").write_bytes((head + "## BRIEF-4 Open items").encode("utf-8"))
    assert run(folder, "consolidate") == 0
    assert body_of(raw(folder)) == body_of(head) + ("## BRIEF-4 Open items\n\n<!-- task:generated open-items -->\n%s\n"
                                                    "<!-- /task:generated -->\n" % status.NOTHING_OPEN)


def test_consolidate_rewrites_markers_on_one_line(folder):
    write(folder, "brief.md", HAND.replace("- A note by hand.\n",
                                           "<!-- task:generated open-items --><!-- /task:generated -->\n"))
    assert block_of(folder) == status.NOTHING_OPEN


def test_consolidate_refuses_a_brief_that_cannot_hold_its_blocks(folder, capsys):
    assert refused(folder, capsys, HAND.split("## BRIEF-4")[0]) == ["- no BRIEF-4 heading to hold the open-items block"]
    assert refused(folder, capsys, "---\ncode: BRIEF\n---\n\n# b\n") == [
        "- no BRIEF-2 heading to hold the requirements block", "- no BRIEF-4 heading to hold the open-items block"]
    unclosed = HAND.replace("<!-- /task:generated -->\n\n## BRIEF-3", "\nBy hand.\n\n## BRIEF-3", 1)
    assert refused(folder, capsys, unclosed) == ["- block requirements has no end marker"]


def test_consolidate_refuses_ids_that_no_longer_hold(folder, capsys):
    obsolete_task(folder)
    write(folder, "decisions/D-06-to-gone.yaml", superseded("D-06", "D-05"))
    write(folder, "decisions/D-07-loop.yaml", superseded("D-07", "D-08"))
    write(folder, "decisions/D-08-loop.yaml", superseded("D-08", "D-07"))
    write(folder, "acs.yaml", ACS + "- id: X-1\n  text: extra\n  status: dropped\n  requirements:\n"
          "    - id: X-1.1\n      text: gone\n      decision: D-05\n      validations: [V-01]\n")
    brief = HAND + "\nSee D-01, D-03, D-04, D-05, D-06, D-07, D-99, X-1, X-1.1, AC-1, AC-1.1, V-01 and BRIEF-3.\n"
    assert refused(folder, capsys, brief) == [
        "- cites D-03, superseded by D-04", "- cites D-05, which is dropped",
        "- cites D-06, superseded by D-05, which is dropped", "- cites D-07, which is superseded",
        "- cites D-99, which does not exist", "- cites X-1, which is dropped", "- cites X-1.1, whose item X-1 is dropped"]


def test_an_old_block_never_refuses_the_brief(folder):
    obsolete_task(folder)
    write(folder, "brief.md", HAND.replace("AC-1.1 (D-01)", "AC-1.1 (D-02)").replace(
        "- A note by hand.\n", "<!-- task:generated open-items -->\n**me**\n- D-05 (open) Gone\n<!-- /task:generated -->\n"))
    run(folder, "consolidate")  # its exit code is the folder's: the loose decisions of obsolete_task may fail the checks
    assert "D-02" not in raw(folder) and "D-05" not in raw(folder)


# task.py merged: records when every PR or local branch reached its target.
PR = "https://github.com/o/skills/pull/%d"
MERGE_FEATURE = ("id: {id}\ntitle: T\nrepo: {repo}\nsize: S\nstatus: done\n{pr}"
                 "story:\n  decisions: [D-01]\n  validations: [V-01]\n"
                 "tasks:\n{tasks}")


def merge_folder(tmp_path, repos, features):
    """A task under tmp_path/skills whose README lists `repos` (dicts) and whose features are
    {id: (repo, pr url or None, [task shas])}."""
    root = tmp_path / "skills" / "2026-11-20-1000-x"
    header = "".join("  - " + "\n    ".join("%s: %s" % kv for kv in r.items()) + "\n" for r in repos)
    write(root, "README.md", "---\nid: 2026-11-20-1000-x\ntitle: X\nrepos:\n%s---\n\n# X\n" % header)
    write(root, "acs.yaml", ACS)
    write(root, "decisions/D-01-source.yaml", D01)
    write(root, "validations/V-01-published.yaml", V01)
    write(root, "journal.yaml", "[]\n")
    write(root, "pending.yaml", "[]\n")
    for fid, (repo, pr, shas) in features.items():
        tasks = "".join("  - id: T%d\n    status: done\n    sha: \"%s\"\n" % (i + 1, s) for i, s in enumerate(shas))
        write(root, ".specs/features/%s/feature.yaml" % fid,
              MERGE_FEATURE.format(id=fid, repo=repo, pr="pr: %s\n" % pr if pr else "", tasks=tasks or "  []\n"))
    return root


def origin(fake, path, merged_into=(), delete=False):
    """A fake repository at `path` with branch feat/x holding one commit, merged into each branch of
    `merged_into` (main is made first; others are cut from it before the merge); returns that commit's sha."""
    path.mkdir(parents=True)
    fake.init(path, [])
    for target in merged_into:
        if target != "main":
            fake.branch(path, target)
    fake.branch(path, "feat/x")
    fake.checkout(path, "feat/x")
    sha = fake.commit(path, "feat: work")
    for target in merged_into:
        fake.checkout(path, target)
        fake.merge(path, "feat/x", "Merge feat/x")
    fake.checkout(path, "main")
    if delete:
        fake.delete_branch(path, "feat/x")
    return sha


def repo_entry(name, origin_path, **extra):
    entry = {"name": name, "origin": str(origin_path).replace("\\", "/"), "worktree": "repos/%s" % name,
             "branch": "feat/x"}
    entry.update(extra)
    return entry


def merged_dates(root):
    return {r["name"]: r.get("merged") for r in status.Task(str(root)).repos()}


def test_merged_records_date_when_all_merged(tmp_path, monkeypatch, capsys):
    git, gh = fakegit.install(monkeypatch), fakegh.install(monkeypatch)
    origin(git, tmp_path / "o-app", merged_into=["custom"])
    gh.pr(PR % 1, "MERGED")
    root = merge_folder(tmp_path, [repo_entry("skills", tmp_path / "o-skills", main="true"),
                                   repo_entry("app", tmp_path / "o-app", target="custom")],
                        {"F1.1-a": ("skills", PR % 1, []), "F1.2-b": ("app", None, [])})
    before = (root / "README.md").read_text(encoding="utf-8")
    assert run(root, "merged") == 0, capsys.readouterr().out
    assert merged_dates(root) == {"skills": datetime.date.today(), "app": datetime.date.today()}
    after = (root / "README.md").read_text(encoding="utf-8")
    assert after.replace("    merged: %s\n" % TODAY, "") == before
    assert "merged: %s on skills, app" % TODAY in capsys.readouterr().out


def test_merged_refuses_open_or_closed_pr(tmp_path, monkeypatch, capsys):
    fakegit.install(monkeypatch)
    gh = fakegh.install(monkeypatch)
    gh.pr(PR % 1, "OPEN")
    gh.pr(PR % 2, "CLOSED")
    gh.pr(PR % 3, "MERGED")
    root = merge_folder(tmp_path, [repo_entry("skills", tmp_path / "o", main="true")],
                        {"F1.1-a": ("skills", PR % 1, []), "F1.2-b": ("skills", PR % 2, []),
                         "F1.3-c": ("skills", PR % 3, [])})
    before = (root / "README.md").read_text(encoding="utf-8")
    assert run(root, "merged") == 1
    out = capsys.readouterr().out
    assert "F1.1-a: PR %s is OPEN" % (PR % 1) in out
    assert "F1.2-b: PR %s is CLOSED" % (PR % 2) in out
    assert "F1.3-c" not in out
    assert (root / "README.md").read_text(encoding="utf-8") == before


STACKED_SHA = "f434d0e1234567890abcdef1234567890abcdef0"


def stacked_folder(tmp_path, monkeypatch, target, status):
    """A task whose PR 1 merged into the target and PR 2 into feat/x-m1, with GitHub's compare of PR 2's merge
    commit against the target answering `status` (None: the compare fails)."""
    fakegit.install(monkeypatch)
    gh = fakegh.install(monkeypatch)
    goal = target or "main"
    gh.pr(PR % 1, "MERGED", base=goal)
    gh.pr(PR % 2, "MERGED", base="feat/x-m1", merge_commit=STACKED_SHA)
    if status:
        gh.compare("o/skills", goal, STACKED_SHA, status)
    extra = {"target": target} if target else {}
    return merge_folder(tmp_path, [repo_entry("skills", tmp_path / "o", main="true", **extra)],
                        {"F1.1-a": ("skills", PR % 1, []), "F2.1-b": ("skills", PR % 2, [])})


@pytest.mark.parametrize("target", [None, "custom"])
@pytest.mark.parametrize("status", ["behind", "identical"])
def test_merged_counts_a_stacked_pr_whose_commit_is_in_the_target(tmp_path, monkeypatch, capsys, target, status):
    root = stacked_folder(tmp_path, monkeypatch, target, status)
    assert run(root, "merged") == 0, capsys.readouterr().out
    assert merged_dates(root) == {"skills": datetime.date.today()}


@pytest.mark.parametrize("target", [None, "custom"])
@pytest.mark.parametrize("status", ["ahead", "diverged"])
def test_merged_refuses_a_stacked_pr_whose_commit_is_not_in_the_target(tmp_path, monkeypatch, capsys, target,
                                                                        status):
    root = stacked_folder(tmp_path, monkeypatch, target, status)
    before = (root / "README.md").read_text(encoding="utf-8")
    assert run(root, "merged") == 1
    out = capsys.readouterr().out
    assert ("F2.1-b: PR %s merged into feat/x-m1; its commit f434d0e is not in %s and no PR of the task carries "
            "it there" % (PR % 2, target or "main")) in out
    assert "F1.1-a" not in out
    assert (root / "README.md").read_text(encoding="utf-8") == before


def test_merged_refuses_a_stacked_pr_whose_commit_cannot_be_checked(tmp_path, monkeypatch, capsys):
    root = stacked_folder(tmp_path, monkeypatch, None, None)
    before = (root / "README.md").read_text(encoding="utf-8")
    assert run(root, "merged") == 1
    out = capsys.readouterr().out
    assert ("F2.1-b: PR %s merged into feat/x-m1; whether f434d0e is in main could not be read: "
            "gh: Not Found (HTTP 404)" % (PR % 2)) in out
    assert (root / "README.md").read_text(encoding="utf-8") == before


def test_merged_names_every_feature_of_a_shared_open_pr(tmp_path, monkeypatch, capsys):
    fakegit.install(monkeypatch)
    fakegh.install(monkeypatch).pr(PR % 1, "OPEN")
    root = merge_folder(tmp_path, [repo_entry("skills", tmp_path / "o", main="true")],
                        {"F1.1-a": ("skills", PR % 1, []), "F1.1-a-comments": ("skills", PR % 1, [])})
    assert run(root, "merged") == 1
    out = capsys.readouterr().out
    assert "F1.1-a: PR %s is OPEN" % (PR % 1) in out
    assert "F1.1-a-comments: PR %s is OPEN" % (PR % 1) in out


CHAIN_FEATURES = ["F1.1-a", "F2.1-b", "F3.1-c"]


def chain_folder(tmp_path, monkeypatch, prs, target=None):
    """A task whose PR n+1 is prs[n] = (state or None when gh cannot read it, base, head, merged at hour,
    compare status of its merge commit against the target or None when the compare fails); a base of "target"
    is the repo's target. PR n's merge commit is the digit n repeated."""
    fakegit.install(monkeypatch)
    gh = fakegh.install(monkeypatch)
    goal = target or "main"
    for n, (state, base, head, hour, compare) in enumerate(prs, 1):
        if state:
            gh.pr(PR % n, state, base=goal if base == "target" else base, head=head,
                  merge_commit=str(n) * 40, merged_at="2026-12-16T%02d:00:00Z" % hour)
        if compare:
            gh.compare("o/skills", goal, str(n) * 40, compare)
    extra = {"target": target} if target else {}
    return merge_folder(tmp_path, [repo_entry("skills", tmp_path / "o", main="true", **extra)],
                        {CHAIN_FEATURES[n]: ("skills", PR % (n + 1), []) for n in range(len(prs))})


def not_in_target(n, base, target="main"):
    return ("%s: PR %s merged into %s; its commit %s is not in %s and no PR of the task carries it there"
            % (CHAIN_FEATURES[n - 1], PR % n, base, str(n) * 7, target))


@pytest.mark.parametrize("target", [None, "custom"])
def test_merged_counts_a_stacked_pr_carried_by_its_parent(tmp_path, monkeypatch, capsys, target):
    root = chain_folder(tmp_path, monkeypatch, [("MERGED", "target", "feat/a", 10, None),
                                                ("MERGED", "feat/a", "feat/b", 9, "diverged")], target)
    assert run(root, "merged") == 0, capsys.readouterr().out
    assert merged_dates(root) == {"skills": datetime.date.today()}


def test_merged_counts_a_three_layer_chain(tmp_path, monkeypatch, capsys):
    root = chain_folder(tmp_path, monkeypatch, [("MERGED", "target", "feat/a", 10, None),
                                                ("MERGED", "feat/a", "feat/b", 9, "diverged"),
                                                ("MERGED", "feat/b", "feat/c", 8, "ahead")])
    assert run(root, "merged") == 0, capsys.readouterr().out
    assert merged_dates(root) == {"skills": datetime.date.today()}


def test_merged_refuses_a_child_merged_after_its_parent(tmp_path, monkeypatch, capsys):
    root = chain_folder(tmp_path, monkeypatch, [("MERGED", "target", "feat/a", 10, None),
                                                ("MERGED", "feat/a", "feat/b", 11, "diverged")])
    before = (root / "README.md").read_text(encoding="utf-8")
    assert run(root, "merged") == 1
    out = capsys.readouterr().out
    assert not_in_target(2, "feat/a") in out
    assert "F1.1-a" not in out
    assert (root / "README.md").read_text(encoding="utf-8") == before


def test_merged_refuses_a_child_whose_parent_did_not_reach_the_target(tmp_path, monkeypatch, capsys):
    root = chain_folder(tmp_path, monkeypatch, [("MERGED", "feat/z", "feat/a", 10, "diverged"),
                                                ("MERGED", "feat/a", "feat/b", 9, "diverged")])
    before = (root / "README.md").read_text(encoding="utf-8")
    assert run(root, "merged") == 1
    out = capsys.readouterr().out
    assert not_in_target(1, "feat/z") in out
    assert not_in_target(2, "feat/a") in out
    assert (root / "README.md").read_text(encoding="utf-8") == before


def test_merged_counts_a_carried_child_whose_compare_fails(tmp_path, monkeypatch, capsys):
    root = chain_folder(tmp_path, monkeypatch, [("MERGED", "target", "feat/a", 10, None),
                                                ("MERGED", "feat/a", "feat/b", 9, None)])
    assert run(root, "merged") == 0, capsys.readouterr().out
    assert merged_dates(root) == {"skills": datetime.date.today()}


@pytest.mark.parametrize("parent, line", [(None, "F1.1-a: PR %s could not be read: " % (PR % 1)),
                                          ("OPEN", "F1.1-a: PR %s is OPEN" % (PR % 1))])
def test_merged_refuses_a_child_whose_parent_is_unreadable_or_open(tmp_path, monkeypatch, capsys, parent, line):
    root = chain_folder(tmp_path, monkeypatch, [(parent, "target", "feat/a", 10, None),
                                                ("MERGED", "feat/a", "feat/b", 9, "diverged")])
    before = (root / "README.md").read_text(encoding="utf-8")
    assert run(root, "merged") == 1
    out = capsys.readouterr().out
    assert line in out
    assert not_in_target(2, "feat/a") in out
    assert (root / "README.md").read_text(encoding="utf-8") == before


def test_merged_refuses_branch_outside_target(tmp_path, monkeypatch, capsys):
    git = fakegit.install(monkeypatch)
    fakegh.install(monkeypatch)
    origin(git, tmp_path / "o", merged_into=[])
    root = merge_folder(tmp_path, [repo_entry("skills", tmp_path / "o", main="true")],
                        {"F1.1-a": ("skills", None, [])})
    before = (root / "README.md").read_text(encoding="utf-8")
    assert run(root, "merged") == 1
    assert "skills: feat/x is not in main" in capsys.readouterr().out
    assert (root / "README.md").read_text(encoding="utf-8") == before


def test_merged_checks_task_commits_when_branch_gone(tmp_path, monkeypatch, capsys):
    git = fakegit.install(monkeypatch)
    fakegh.install(monkeypatch)
    done = origin(git, tmp_path / "done", merged_into=["main"], delete=True)
    root = merge_folder(tmp_path / "a", [repo_entry("skills", tmp_path / "done", main="true")],
                        {"F1.1-a": ("skills", None, [done])})
    assert run(root, "merged") == 0, capsys.readouterr().out
    assert merged_dates(root) == {"skills": datetime.date.today()}

    lost = origin(git, tmp_path / "lost", merged_into=[], delete=True)
    root = merge_folder(tmp_path / "b", [repo_entry("skills", tmp_path / "lost", main="true")],
                        {"F1.1-a": ("skills", None, [lost])})
    capsys.readouterr()
    assert run(root, "merged") == 1
    assert "skills: feat/x is gone and %s is not in main" % lost in capsys.readouterr().out
    assert merged_dates(root) == {"skills": None}


def test_merged_skips_task_commits_of_another_repo(tmp_path, monkeypatch, capsys):
    git = fakegit.install(monkeypatch)
    fakegh.install(monkeypatch)
    done = origin(git, tmp_path / "done", merged_into=["main"], delete=True)
    root = merge_folder(tmp_path, [repo_entry("skills", tmp_path / "done", main="true")],
                        {"F1.1-a": ("skills", None, [done])})
    feature = root / ".specs/features/F1.1-a/feature.yaml"
    with open(feature, "a", encoding="utf-8") as f:  # a task committed to the home, which main never holds
        f.write("  - id: T2\n    status: done\n    repo: C:/projects/home\n    sha: \"abc1234\"\n")
    assert run(root, "merged") == 0, capsys.readouterr().out
    assert merged_dates(root) == {"skills": datetime.date.today()}


def test_merged_refuses_gone_branch_without_task_commits(tmp_path, monkeypatch, capsys):
    git = fakegit.install(monkeypatch)
    fakegh.install(monkeypatch)
    origin(git, tmp_path / "o", merged_into=[], delete=True)
    root = merge_folder(tmp_path, [repo_entry("skills", tmp_path / "o", main="true")],
                        {"F1.1-a": ("skills", None, []), "F1.2-b": ("other", None, ["abc1234"])})
    before = (root / "README.md").read_text(encoding="utf-8")
    assert run(root, "merged") == 1
    assert "skills: feat/x is gone and no task commit is recorded to check" in capsys.readouterr().out
    assert (root / "README.md").read_text(encoding="utf-8") == before


def test_merged_defaults_target_to_main(tmp_path, monkeypatch, capsys):
    git = fakegit.install(monkeypatch)
    fakegh.install(monkeypatch)
    origin(git, tmp_path / "in-main", merged_into=["main"])
    root = merge_folder(tmp_path / "a", [repo_entry("skills", tmp_path / "in-main", main="true")],
                        {"F1.1-a": ("skills", None, [])})
    assert run(root, "merged") == 0, capsys.readouterr().out

    origin(git, tmp_path / "in-custom", merged_into=["custom"])
    root = merge_folder(tmp_path / "b", [repo_entry("skills", tmp_path / "in-custom", main="true")],
                        {"F1.1-a": ("skills", None, [])})
    capsys.readouterr()
    assert run(root, "merged") == 1
    assert "skills: feat/x is not in main" in capsys.readouterr().out


def test_merged_refuses_an_open_pr_feature(tmp_path, monkeypatch, capsys):
    fakegit.install(monkeypatch)
    gh = fakegh.install(monkeypatch)
    gh.pr(PR % 1, "MERGED")
    root = merge_folder(tmp_path, [repo_entry("skills", tmp_path / "o", main="true")],
                        {"F1.1-a": ("skills", PR % 1, [])})
    pr_feature = "id: m1-pr\ntitle: M1 PR\nsize: S\nstatus: %s\nkind: pr\nrepo: skills\npr: " + PR % 1 + "\n"
    write(root, ".specs/features/m1-pr/feature.yaml", pr_feature % "approved")
    before = (root / "README.md").read_text(encoding="utf-8")
    capsys.readouterr()
    assert run(root, "merged") == 1
    assert "m1-pr: PR feature is open: finish it once its PR merged" in capsys.readouterr().out
    assert (root / "README.md").read_text(encoding="utf-8") == before
    write(root, ".specs/features/m1-pr/feature.yaml", pr_feature % "done")
    assert run(root, "merged") == 0, capsys.readouterr().out
    assert merged_dates(root) == {"skills": datetime.date.today()}


def test_abandon_records_the_reason_and_drops_what_is_open(tmp_path, capsys):
    root = merge_folder(tmp_path, [repo_entry("skills", tmp_path / "o", main="true")], {"F1.1-a": ("skills", None, [])})
    write(root, "decisions/D-02-name.yaml", D02)
    write(root, "validations/V-02-spike.yaml", "id: V-02\ntitle: S\nstatus: failed\ndecides: [D-02]\nhow: h\n")
    assert run(root, "abandon", "--why", "Costs more than it saves.") == 0, capsys.readouterr().out
    assert "abandoned: %s; dropped D-02, V-01, V-02" % TODAY in capsys.readouterr().out
    readme = status.Task(str(root)).readme()
    assert (readme["abandoned"], readme["abandoned_why"]) == (datetime.date.today(), "Costs more than it saves.")
    assert load(root, "decisions/D-01-source.yaml")["status"] == "decided"
    d02 = load(root, "decisions/D-02-name.yaml")
    assert (d02["status"], d02["why"].strip()) == ("dropped", "Costs more than it saves.")
    for rel in ("validations/V-01-published.yaml", "validations/V-02-spike.yaml"):
        v = load(root, rel)
        assert (v["status"], v["evidence"].strip()) == ("dropped", "Costs more than it saves.")

    before = (root / "README.md").read_text(encoding="utf-8")
    assert run(root, "abandon", "--why", "Again.") == 1
    assert "ERROR: the task is already abandoned" in capsys.readouterr().out
    assert (root / "README.md").read_text(encoding="utf-8") == before


# The router (SKILL.md) names a file for every step and every command the scripts know.
SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def skill_text(*parts, skill="task"):
    """The text of a file of this skill, or of its sibling `skill`."""
    with open(os.path.join(os.path.dirname(SKILL_DIR), skill, *parts), encoding="utf-8") as f:
        return f.read()


def step_text(name, skill="task"):
    """The text of steps/<name>.md of this skill, or of its sibling `skill`."""
    return skill_text("steps", "%s.md" % name, skill=skill)


def numbered_step(text, number):
    """The numbered step `number` of a step text, up to the next one."""
    return re.split(r"^%d\. " % (number + 1), re.split(r"^%d\. " % number, text, maxsplit=1, flags=re.M)[1],
                    maxsplit=1, flags=re.M)[0]


def router_section(heading):
    """The lines of SKILL.md under `## <heading>`, up to the next `## ` heading."""
    text = open(os.path.join(SKILL_DIR, "SKILL.md"), encoding="utf-8").read()
    body = text.split("\n## %s\n" % heading, 1)[1]
    return body.split("\n## ", 1)[0]


def test_router_names_a_file_for_every_step():
    source = open(os.path.join(SKILL_DIR, "scripts", "step.py"), encoding="utf-8").read()
    steps = set(re.findall(r'at\("(\w+)"', source)) | {"start", "resume"}
    assert "done" not in steps, "step.py still gives done: a finished task goes to close"
    rows = dict(re.findall(r"^\| `(\w+)` \| `(steps/[\w.-]+)` \|", router_section("Steps"), re.M))
    assert steps <= set(rows), "steps with no row in the router: %s" % sorted(steps - set(rows))
    missing = sorted(f for f in set(rows.values()) if not os.path.isfile(os.path.join(SKILL_DIR, f)))
    assert not missing, "the router names files that do not exist: %s" % missing


def test_router_has_free_text_table():
    source = open(os.path.join(SKILL_DIR, "scripts", "route.py"), encoding="utf-8").read()
    routes = set(re.findall(r'Route\("(\w+)', source))
    assert routes == {"step", "feedback", "continue", "question", "item", "none"}
    section = router_section("Free text")
    rows = set(re.findall(r"^\| `(\w+)", section, re.M))
    assert routes <= rows, "routes with no row: %s" % sorted(routes - rows)
    for kind in ("a question", "a request", "a fact", "new work", "mid-session"):
        assert kind in section, kind
    assert "write nothing unless the answer brings a new fact, which goes to `context/` and the journal" in section
    resume = open(os.path.join(SKILL_DIR, "steps", "resume.md"), encoding="utf-8").read()
    assert '`status.py <target> --text "' in resume and "Free text" in resume


@pytest.mark.parametrize("step", ["decide", "plan", "review", "feedback"])
def test_steps_propose_a_follow_up_for_an_improvement(step):
    text_of = open(os.path.join(SKILL_DIR, "steps", "%s.md" % step), encoding="utf-8").read()
    lines = [line for line in text_of.splitlines() if "task.py new follow-up" in line]
    assert lines and all("improvement" in line and "propose" in line for line in lines), step


def test_format_tells_a_follow_up_from_a_pending_item():
    text_of = open(os.path.join(SKILL_DIR, "reference", "format.md"), encoding="utf-8").read()
    rows = [line for line in text_of.splitlines() if line.startswith("|")]
    assert any(r.startswith("| `follow-ups.yaml` | YAML |") and "`FU-n`" in r for r in rows), "Files"
    assert any(r.startswith("| `D-nn`") and "`FU-n`" in r and "follow-up" in r for r in rows), "Ids"
    status_row = next(r for r in rows if r.startswith("| follow-up |"))
    assert "| `follow-ups.yaml` |" in status_row and "`task.py close`" in status_row and "`close.py --close-item`" in status_row
    where = next(line for line in text_of.splitlines() if "Where each thing goes" in line)
    assert "what the task still lacks" in where and "pending" in where
    assert "improvement for later" in where and "follow-up" in where


def test_router_names_a_file_for_every_command():
    rows = dict(re.findall(r"^\| `(\w+)` \| `(steps/[\w.-]+)` \|", router_section("Steps"), re.M))
    route_doc = open(os.path.join(SKILL_DIR, "docs", "route.md"), encoding="utf-8").read()
    for name, command in status.commands().items():
        if command["read"] is None:
            continue
        assert rows.get(name) == command["read"], name
        assert os.path.isfile(os.path.join(SKILL_DIR, command["read"])), command["read"]
        if name not in status.task_step.STEP_FILES:
            assert "`%s`" % name in route_doc, "docs/route.md leaves out the command %s" % name
    assert status.commands()["feedback"]["read"] == "steps/feedback.md"


def feedback_steps():
    text = open(os.path.join(SKILL_DIR, "steps", "feedback.md"), encoding="utf-8").read()
    return {int(n): body for n, body in re.findall(r"^(\d+)\. (.*?)(?=^\d+\. |\Z)", text, re.M | re.S)}


def test_feedback_step_reads_threads_base_and_ci():
    steps = feedback_steps()
    assert "the text names" in steps[1] and "`pr:`" in steps[1]
    for read in ("fetch_comments.py --pr <n>", "gh pr view <n> --json baseRefName,mergeable,mergeStateStatus",
                 "gh pr checks <n>"):
        assert read in steps[2], read


def test_feedback_step_records_the_round_in_the_pr_feature():
    steps = feedback_steps()
    record = steps[3]
    assert "the `kind: pr` feature whose `pr:` is the PR's URL" in record
    assert "flow.py finding <pr-feature> --text T --source pr-comment --comment-id <id>" in record
    assert "number at the end of its `url`" in record
    assert "flow.py finding <pr-feature> --text" in record and "--source ci" in record
    text = open(os.path.join(SKILL_DIR, "steps", "feedback.md"), encoding="utf-8").read()
    assert "pr<n>-comments" not in text and "--stage-reviews" not in text and "<round>" not in text
    triage = steps[4]
    assert "**review** format" in triage and "`finding <pr-feature> R-n --action fix --task T<n>`" in triage
    assert "`<pr-feature>`'s `feature.yaml`" in triage and "covering its `AC1`" in triage


def test_feedback_step_gives_a_pr_without_one_its_feature():
    record = feedback_steps()[3]
    rule = record[record.index("has none"):]
    create = ["flow.py new <name> --title \"<what the PR delivers>\" --size S --repo <repo> --pr-feature",
              "flow.py approve <name> spec", "flow.py pr <name> --url <url>"]
    assert all(c in rule for c in create)
    assert [rule.index(c) for c in create] == sorted(rule.index(c) for c in create)
    assert "`steps/pr.md`" in rule


def test_feedback_step_ends_a_round_without_finishing_the_pr_feature():
    close = feedback_steps()[8]
    assert "`flow.py set <pr-feature> AC1 pass`" in close and "every fix task of the round is `verifying`" in close
    assert "stays open" in close and "`steps/finish.md`" in close
    assert "flow.py finish" not in close and "flow.py review" not in close


def test_feedback_step_asks_on_a_pr_closed_unmerged():
    watch = feedback_steps()[9]
    closed = watch[watch.index("`<url>: closed`"):]
    assert "**question**" in closed and "reopened" in closed and "replaced" in closed and "abandoned" in closed
    assert "stays open" in closed


REPLY_OPENING = "`🤖 *Written by Claude (AI assistant) on behalf of the PR author.*`"


def test_feedback_step_runs_the_round_under_one_judge_stop():
    steps = feedback_steps()
    stops = [n for n, body in steps.items() if "judge category `feedback`" in body]
    assert stops == [4, 6], stops
    triage = steps[4]
    assert "**review** format" in triage and "reply draft" in triage and REPLY_OPENING in triage
    assert "--action fix --task T<n>" in triage
    assert "locally" in steps[5] and "git merge" in steps[5] and "documents a rebase" in steps[5]
    send = steps[6]
    assert "no stop of its own" in send and "git push" in send and "thread_action.py" in send
    assert "gh pr comment --body-file" in send
    assert "--force-with-lease" in send and "**outbound**" in send
    assert send.count("**outbound**") == 1 and send.index("--force-with-lease") < send.index("**outbound**")
    close = next(body for body in steps.values() if "flow.py set <pr-feature> AC1 pass" in body)
    assert "journal" in close and "--commit" in close


def test_feedback_step_asks_escalated_findings_last():
    steps = feedback_steps()
    triage = steps[4]
    assert "`ask the user: escalate`" in triage and "`auto`" in triage and "`reason`" in triage
    assert "keep no outcome" in triage
    escalated = steps[7]
    assert "**question**" in escalated and "same round" in escalated
    assert "their triage (step 4)" in escalated and "`finding <pr-feature> R-n --action ...`" in escalated
    assert "reply drafts" in escalated and "step 5 on" in escalated


def test_feedback_step_escalate_without_a_finding_goes_to_the_owner():
    triage = feedback_steps()[4]
    rule = triage[triage.index("names no `R-n` of the round"):]
    assert "the whole triage goes to the owner" in rule and "as in shadow" in rule
    assert "no outcome is recorded" in rule and "nothing is fixed, pushed or posted" in rule


def test_feedback_step_fixes_a_milestone_pr_in_a_detached_worktree():
    steps = feedback_steps()
    add = "`git -C <origin> worktree add --detach <task>/repos/<repo>-<mid> origin/<branch>-<mid>`"
    assert add in steps[1] and "`--root`" in steps[1] and "never writes to the task worktree" in steps[1]
    assert "`git push origin HEAD:refs/heads/<branch>-<mid>`" in steps[6]
    assert "`git -C <origin> worktree remove <task>/repos/<repo>-<mid>`" in steps[8]
    assert "steps/pr.md" in steps[1]


def test_pr_step_merges_earlier_milestone_fixes():
    text = open(os.path.join(SKILL_DIR, "steps", "pr.md"), encoding="utf-8").read()
    head_base = text.split("2. **Head and base.**", 1)[1].split("\n3. ", 1)[0]
    fixes = head_base.split("Fixes: ", 1)[1]
    assert "`git merge origin/<branch>-<mid>`" in fixes and "each earlier milestone PR" in fixes
    assert "before the push" in fixes
    assert "before the next feature's build starts" in fixes
    assert "whose head still exists on the remote" in fixes and "already in the target" in fixes

def test_feedback_step_ends_starting_the_watch():
    steps = feedback_steps()
    watch = steps[max(steps)]
    assert "Monitor" in watch and "`python <skill-dir>/scripts/watch.py <task> --pr <url> --state <file>`" in watch
    assert "the same `--state`" in watch
    assert "`timeout_ms` 1800000" in watch and "re-arm" in watch and "until the script exits" in watch
    assert "new round" in watch and "build task this same session has in progress" in watch
    assert "TaskStop" in watch
    assert "When no watch of this PR runs in this session" in watch and "keep it" in watch
    assert "go to step 9" in steps[2] and "say so and stop" not in steps[2]


def test_pr_step_watches_the_pr_it_opened():
    text = open(os.path.join(SKILL_DIR, "steps", "pr.md"), encoding="utf-8").read()
    end = text.split("5. **End of a milestone PR.**", 1)[1].split("\n", 1)[0]
    assert "new window" in end and "starts the watch" in end and "`feedback.md` step 9" in end
    assert "End the session there" not in end and "/clear" not in end
    assert "After the final PR it starts the watch too" in end


def test_resume_reads_an_open_pr():
    text = open(os.path.join(SKILL_DIR, "steps", "resume.md"), encoding="utf-8").read()
    pr = text.split("3. ", 1)[1].split("\n\n", 1)[0]
    assert "`pr:`" in pr and "`OPEN`" in pr and "`feedback.md` step 2" in pr
    assert "`steps/feedback.md`" in pr and "waits on its reviewer" in pr


def test_router_outbound_rule_names_the_feedback_round():
    router = open(os.path.join(SKILL_DIR, "SKILL.md"), encoding="utf-8").read()
    rule = router.split("- **Outbound needs a yes.**", 1)[1].split("\n- ", 1)[0]
    assert "review round" in rule and "judge's pass" in rule and "`steps/feedback.md`" in rule
    assert "force push" in rule and "temporary worktree" in rule

def test_merge_reads_an_open_pr_before_stopping():
    text = open(os.path.join(SKILL_DIR, "steps", "finish.md"), encoding="utf-8").read()
    merge = text.split("## merge\n", 1)[1].split("\n## ", 1)[0]
    assert "reviewDecision" not in merge
    reads = [merge.index(r) for r in ("gh pr view <n> --json mergeStateStatus", "gh pr checks <n>",
                                      "fetch_comments.py --pr <n>")]
    to_feedback, stop = merge.index("go to `steps/feedback.md`"), merge.index("waits on its reviewer: say so and stop")
    assert max(reads) < to_feedback < stop


def test_finish_step_closes_the_pr_feature_before_merged():
    text = open(os.path.join(SKILL_DIR, "steps", "finish.md"), encoding="utf-8").read()
    merge = text.split("## merge\n", 1)[1].split("\n## ", 1)[0]
    close = ["`flow.py review <pr-feature>`", "`flow.py set <pr-feature> AC1 pass`", "`flow.py finish <pr-feature>`"]
    where = [merge.index(c) for c in close]
    assert where == sorted(where) and max(where) < merge.index("`task.py <task> merged`")
    assert "`<url>: merged`" in merge and "the user says" in merge
    assert "milestone PR merged while the task goes on" in merge
    watch = feedback_steps()[9]
    assert "`<url>: merged`" in watch and "`steps/finish.md`" in watch


def test_pr_step_finishes_the_merge_feature_before_merged():
    text = open(os.path.join(SKILL_DIR, "steps", "pr.md"), encoding="utf-8").read()
    local = text[text.index("A repo that takes no PR"):]
    close = ["`flow.py review merge`", "`flow.py set merge AC1 pass`", "`flow.py finish merge`"]
    where = [local.index(c) for c in close]
    assert where == sorted(where) and max(where) < local.index("`task.py <task> merged`")


def test_finish_step_ends_with_the_close_command():
    text = open(os.path.join(SKILL_DIR, "steps", "finish.md"), encoding="utf-8").read()
    end = text.split("## finish\n", 1)[1].strip().rsplit("\n", 1)[-1]
    end = end[end.index("Then print"):]
    assert "`status.py <task> --next`" in end and "`/task <slug> close`" in end
    assert "and stop" in end and "only when the user asks for it" in end


def test_resume_waits_for_the_close_ask():
    text = open(os.path.join(SKILL_DIR, "steps", "resume.md"), encoding="utf-8").read()
    close = text.split("\n4. **At Step `close`**", 1)[1].split("\n\n", 1)[0]
    assert "Route is `step close`" in close
    assert "`continue` included" in close and "`question` or `item` route first" in close
    assert close.index("first") < close.index("`/task <slug> close`") < close.index("stop")


def test_router_step_files_match_status():
    rows = dict(re.findall(r"^\| `(\w+)` \| `(steps/[\w.-]+)` \|", router_section("Steps"), re.M))
    files = status.task_step.STEP_FILES
    assert {s: rows.get(s) for s in files} == files
    for flow in status.task_step.FLOW_FILES.values():
        assert os.path.isfile(os.path.join(SKILL_DIR, "..", "flow", flow)), flow


def test_router_names_every_command_and_option():
    spans = [s.replace("\\|", "|") for s in re.findall(r"`(task\.py <task> [^`]*)`", router_section("Writing the files"))]

    def subcommands(parser):
        return next((a.choices for a in parser._actions if isinstance(a, argparse._SubParsersAction)), {})

    def options(parser):
        return {o for a in parser._actions for o in a.option_strings if o not in ("-h", "--help")}

    shared = [s for s in spans if s.startswith("task.py <task> <command>")]
    commands = {}
    for name, parser in subcommands(task_cli.build_parser()).items():
        kinds = subcommands(parser)
        commands.update({"%s %s" % (name, k): p for k, p in kinds.items()} if kinds else {name: parser})
    for command, parser in commands.items():
        named = [s for s in spans if re.match(r"task\.py <task> %s(\s|$)" % re.escape(command), s)]
        assert named, "the router names no `task.py <task> %s`" % command
        absent = sorted(o for o in options(parser) if not any(o in s for s in named + shared))
        assert not absent, "the router's `%s` leaves out %s" % (command, absent)


def test_texts_give_the_reading_of_a_request_one_home():
    for step in ("start", "decide"):
        line = next(line for line in step_text(step).splitlines() if "how the request was read" in line)
        assert "`comment`" in line and "`acs.yaml`" in line and "a decision when there was a real alternative" in line, step
    requirements = skill_text("reference", "format.md").split("## Requirements and the decision tree", 1)[1].split("\n## ", 1)[0]
    rule = next(line for line in requirements.splitlines() if "`comment`" in line)
    assert "how the request was read" in rule and "real alternative" in rule
    template = skill_text("templates", "brief.md")
    assert "departs from the base text" not in template and "follow-up" not in template
    by_hand = next(line for line in skill_text("docs", "brief.md").splitlines() if line.startswith("BRIEF-4 starts with"))
    assert "Hand prose" in by_hand and "follow-up" not in by_hand


def test_only_consolidate_names_the_brief():
    texts = [os.path.join(SKILL_DIR, folder, name) for folder in ("steps", "judge")
             for name in os.listdir(os.path.join(SKILL_DIR, folder)) if name != "consolidate.md"]
    naming = [path for path in texts if re.search(r"\bbrief\b", open(path, encoding="utf-8").read(), re.I)]
    assert texts and not naming, "files naming the brief: %s" % naming


def test_texts_offer_the_brief_on_request():
    router = skill_text("SKILL.md")
    flow = next(line for line in router.splitlines() if line.startswith("start ──►"))
    assert "consolidate" not in flow and "decide ──► plan" in flow
    row = next(line for line in router.splitlines() if line.startswith("| `consolidate` |"))
    assert "on request" in row and "at any step" in row
    sync = next(line for line in router.splitlines() if "`task.py <task> sync`" in line)
    assert "brief" not in sync
    assert "only on request" in step_text("consolidate") and "When the step is `consolidate`" not in step_text("consolidate")
    layout = skill_text("reference", "format.md")
    files_row = next(line for line in layout.splitlines() if line.startswith("| `brief.md` |"))
    assert "optional" in files_row and "`status.py` also fails" not in layout
    assert "every `task.py` command writes between" not in layout
    assert "| `consolidate` |" not in skill_text("docs", "step.md")


def test_router_names_next_and_the_plan_row_ends_with_it():
    router = open(os.path.join(SKILL_DIR, "SKILL.md"), encoding="utf-8").read()
    assert "`status.py <task> --next` prints only the command that opens the next session" in router
    assert "`/task <slug> <F-id>`" in router and "`/task <slug> <step>`" in router
    rows = dict(re.findall(r"^\| `(\w+)` \| `steps/[\w.-]+` \| (.*) \|$", router_section("Steps"), re.M))
    assert "ends with the first feature's command" in rows["plan"]
    assert "first feature with" not in rows["plan"]


def test_plan_step_ends_with_the_next_command():
    text = open(os.path.join(SKILL_DIR, "steps", "plan.md"), encoding="utf-8").read()
    end = text.split("**End of the plan session.**", 1)[1].split("\n", 1)[0]
    assert "`flow.py roadmap --approve`" in end and "`status.py <task> --next`" in end
    assert "open a new session" in end
    assert "without starting the first feature's spec" in end


def test_plan_step_rereads_before_the_milestones():
    plan = step_text("plan")
    gate, reread, roadmap = (numbered_step(plan, n) for n in (1, 2, 3))
    assert "`status.py --gate plan`" in gate
    assert "Proposed decisions pass" in gate and "Assumptions of the roadmap stop" in gate
    assert "active decisions" in reread and "requirements" in reread and "together" in reread
    assert "`steps/roadmap.md`" in roadmap, "the roadmap is drafted before the reread"
    milestones = next(line for line in plan.splitlines() if "Milestones come from" in line)
    assert "active decisions" in milestones and "validations" in milestones and "`roadmap.yaml`" in milestones


def test_plan_step_shows_conflicts_as_blockers():
    reread = numbered_step(step_text("plan"), 2)
    assert "contradict" in reread and "no decision settles" in reread
    assert "**Blockers** of the roadmap stop" in reread and "no file and no stop of its own" in reread
    recorded = reread.index("a decision")
    assert "`task.py supersede`" in reread and recorded < reread.index("before `flow.py roadmap --approve`")


def test_pr_step_opens_a_stacked_milestone_pr():
    text = open(os.path.join(SKILL_DIR, "steps", "pr.md"), encoding="utf-8").read()
    head_base = text.split("2. **Head and base.**", 1)[1].split("\n3. ", 1)[0]
    assert "`git push origin HEAD:refs/heads/<branch>-<milestone id in lower case>`" in head_base
    assert "The final PR pushes the task branch" in head_base
    base = head_base.split("Base: ", 1)[1]
    order = ["the PR base the repo documents", "the latest earlier milestone PR of the same repo",
             "`gh pr view <url> --json state,headRefName`",
             "merged or closed, or there is none, the repo's target"]
    assert all(p in base for p in order) and [base.index(p) for p in order] == sorted(base.index(p) for p in order)
    stop = text.split("\n3. ", 1)[1].split("\n4. ", 1)[0]
    assert "judge category `pr-open`" in stop and "`gh pr create --draft --base <base> --head <head>`" in stop
    assert "`mergeable_alone` reason" in stop and "diff range" in stop
    assert "`flow.py pr <feature> --url U`" in text.split("\n4. ", 1)[1].split("\n5. ", 1)[0]
    end = text.split("5. **End of a milestone PR.**", 1)[1].split("\n", 1)[0]
    assert "`status.py <task> --next`" in end and "open a new session" in end
    assert "(`merge: local` in the README;" in text and "gets no milestone PR" in text


def test_format_documents_merge_local():
    def read(*parts):
        return open(os.path.join(SKILL_DIR, *parts), encoding="utf-8").read()
    repos = read("reference", "format.md").split("## Repos", 1)[1]
    assert "    merge: local " in repos
    assert "`merge: local` marks a repo whose work merges into its `target` on this machine, with no PR" in repos
    assert "no PR when a milestone ends" in repos
    folder = read("steps", "start.md").split("3. **Folder.**", 1)[1].split("\n", 1)[0]
    assert "`merge: local` on a repo whose work merges locally into its target" in folder


def test_router_names_every_close_command():
    import close as close_cli
    router = open(os.path.join(SKILL_DIR, "SKILL.md"), encoding="utf-8").read()
    sub = next(a for a in close_cli.build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    folder = {"restore": "<closed-folder>"}  # restore runs on the closed folder, once the task folder is gone
    absent = sorted(c for c in sub.choices if "`close.py %s %s" % (folder.get(c, "<task>"), c) not in router)
    assert not absent, "the router names no `close.py <task|closed-folder> <command>` for %s" % absent
    retro_row = next(line for line in router.splitlines() if "`close.py <task> retro`" in line)
    assert "writes nothing" in retro_row, "the router does not say that the retro writes nothing"
    spans = re.findall(r"`(close\.py [^`]*)`", router)
    top = {o for a in close_cli.build_parser()._actions for o in a.option_strings if o not in ("-h", "--help")}
    absent = sorted(o for o in top if not any(re.search(re.escape(o) + r"(\s|\]|$)", s) for s in spans))
    assert not absent, f"the router names no `close.py ...` with {absent}"
    steps = open(os.path.join(SKILL_DIR, "steps", "close.md"), encoding="utf-8").read()
    first = steps.split("\n1. ", 1)[1].split("\n", 1)[0]
    assert "close.py <task> check" in first, "steps/close.md does not start with the check"


def test_close_step_runs_the_retro_before_the_preview():
    steps = open(os.path.join(SKILL_DIR, "steps", "close.md"), encoding="utf-8").read()
    numbered = steps.split("\n1. ", 1)[1]
    retro = numbered.index("close.py <task> retro")
    assert numbered.index("close.py <task> check") < retro < numbered.index("close.py <task> preview")
    step = numbered[numbered.rindex("\n", 0, retro):numbered.index("\n", retro)]
    for needed in ("no judged stops", "its source", "**plan** stop", "names no judge category",
                   "task.py <task> autonomy --stop <category> --mode <mode>", "task.py <task> new follow-up", "`JV`"):
        assert needed in step, "the retro step of steps/close.md says nothing of %s" % needed


def test_close_step_settles_pending_items_first():
    steps = open(os.path.join(SKILL_DIR, "steps", "close.md"), encoding="utf-8").read()
    numbered = [s for s in steps.split("\n") if s[:1].isdigit() and ". " in s[:4]]
    check, settle = numbered[0], numbered[1]
    assert "pending item" in check and "move with the closed task" not in steps and "move on their own" not in steps
    for needed in ("**question**", "current state of the project", "task.py <task> close P-n", "--status dropped", "task.py <task> defer P-n"):
        assert needed in settle, "steps/close.md does not settle an open P-n with %s" % needed
    later = [s[:20] for s in numbered[2:] if re.search(r"task\.py <task> (?:close|defer) P-n", s)]
    assert not later, "a later step of steps/close.md still settles a P-n"


def test_close_step_records_follow_ups_before_write():
    steps = open(os.path.join(SKILL_DIR, "steps", "close.md"), encoding="utf-8").read()
    numbered = [s for s in steps.split("\n") if s[:1].isdigit() and ". " in s[:4]]
    archive = next(s for s in numbered if s.startswith("6. **Archive.**"))
    assert 0 < archive.index("task.py <task> new follow-up") < archive.index("commit") < archive.index("close.py <task> archive")
    preview = next(s for s in numbered if s.startswith("4. **Preview.**"))
    assert "open `FU-n`" in preview and "task.py <task> close FU-n" in preview
    write_step = next(s for s in numbered if s.startswith("7. **Write.**"))
    assert "open `FU-n`" in write_step and "ids" in write_step


def test_close_steps_write_before_remove():
    steps = open(os.path.join(SKILL_DIR, "steps", "close.md"), encoding="utf-8").read()
    numbered = steps.split("\n1. ", 1)[1]
    order = [numbered.rindex("close.py <task> %s" % c) for c in ("archive", "write", "remove")]
    assert order == sorted(order), "steps/close.md runs archive, write and remove out of order"
    between = numbered[order[1]:order[2]]
    for needed in ("TODO", "Summary", "Lessons", "commit"):
        assert needed in between, "steps/close.md says nothing of %s between write and remove" % needed
    assert "**outbound**" not in steps, "steps/close.md still stops before the removal"
    run_remove = numbered.rindex("close.py <task> remove")  # the step that runs it, after the stop that names it
    remove_step = numbered[numbered.rindex("\n", 0, run_remove):run_remove]
    assert "no stop of its own" in remove_step and "approved it" in remove_step, \
        "steps/close.md does not run remove on the close stop's approval"
    preview_step = numbered[numbered.index("close.py <task> preview"):numbered.index("\n5. ")]
    assert "BRIEF" not in preview_step and "follow-up" in preview_step, \
        "steps/close.md does not list the proposed follow-ups with the preview"
    assert "current state of the project" in preview_step and "task.py <task> close FU-n" in preview_step, \
        "steps/close.md does not check the open items against the project before carrying them on"
    assert "close.py <closed-folder> restore" in steps
    for doc, names in (("docs/close.md", ("<task> write", "<task> remove", "<closed-folder> restore")),
                       ("reference/format.md", ("closed.md", "follow-ups.yaml", "manifest.yaml", "files.zip"))):
        text = open(os.path.join(SKILL_DIR, *doc.split("/")), encoding="utf-8").read()
        assert all(n in text for n in names), "%s leaves out one of %s" % (doc, names)


def test_review_step_leaves_the_independent_review_to_the_pr_step():
    review = step_text("review")
    close = numbered_step(review, 3)
    assert "--goal" not in review and "no independent review" in close and "`steps/pr.md` step 3" in close
    branch = numbered_step(review, 4)
    assert "`hygiene-review`" in branch and "--stage-reviews" in branch and "independent" not in branch
    assert "Done when the Step reads `pr`" in review and "Done when `status.py --gate pr`" not in review


def test_pr_step_round_reads_instruction_files_from_git_with_exact_case():
    lookup = skill_text("reviews", "independent.md", skill="code-review").split("## Instruction files")[1]
    assert "`git ls-tree --name-only HEAD <folder>/`" in lookup and "exact case" in lookup
    assert "never test a path on disk" in lookup


def test_pr_step_sets_the_check_only_after_a_round_with_fixes():
    settle = numbered_step(step_text("pr"), 3).split("   4. ")[1].split("   5. ")[0]
    assert settle.index("once every fix task is `verifying`") < settle.index("`flow.py set <name> AC1 pass`")
    assert "A round with no fix sets nothing" in settle


def test_pr_step_runs_the_round_before_the_open_stop():
    text = step_text("pr")
    stop = numbered_step(text, 3)
    order = ["--pr-feature", "`pr.md`", "`/code-review --reviews independent --pr <specs>/features/<name>/pr.md",
             "findings stop of `/flow` CLOSE step 4", "Update `pr.md`", "`status.py --gate pr`", "judge category `pr-open`",
             "`--body-file`"]
    assert all(p in stop for p in order), [p for p in order if p not in stop]
    assert [stop.index(p) for p in order] == sorted(stop.index(p) for p in order)
    assert "`flow.py pr <feature> --url U`" in numbered_step(text, 4) and "the PR's own feature" in numbered_step(text, 4)
    local = text.split("(`merge: local` in the README;", 1)[1]
    assert "step 3" in local and "`merge`" in local and "`pr.md` as the merge message" in local
    assert "`task.py <task> merged`" in local and "No `flow.py pr` follows" in local


def test_review_and_pr_steps_fall_back_to_the_readme():
    assert "without a roadmap, the README's Problem" in numbered_step(step_text("pr"), 1)


def test_pr_step_collects_the_roadmap_and_the_notes():
    material = numbered_step(step_text("pr"), 1)
    for needed in ("`status.py --pr-notes`", "`roadmap.yaml`", "PR template", "title and branch rules"):
        assert needed in material, needed


def test_close_step_reads_the_sources():
    steps = step_text("close")
    preview, fill = numbered_step(steps, 4), numbered_step(steps, 8)
    assert "an improvement found in the work that has no `FU-n` yet" in preview
    summary = fill.split("Summary says", 1)[1].split("Lessons says", 1)[0]
    for source in ("README", "`acs.yaml`", "timeline"):
        assert source in summary, source


def test_close_step_has_one_judge_stop():
    steps = open(os.path.join(SKILL_DIR, "steps", "close.md"), encoding="utf-8").read()
    numbered = [s for s in steps.split("\n") if s[:1].isdigit() and ". " in s[:4]]
    judged = [i for i, s in enumerate(numbered) if "judge category `close`" in s]
    assert len(judged) == 1 and steps.count("judge category `") == 1, "steps/close.md has more than one judge stop"
    preview = next(i for i, s in enumerate(numbered) if "close.py <task> preview" in s)
    archive = next(i for i, s in enumerate(numbered) if "close.py <task> archive" in s)
    assert preview < judged[0] < archive, "the close stop does not sit between the preview and the archive"
    stop = numbered[judged[0]]
    for needed in ("**plan** stop", "globs", "follow-ups", "not carried on", "close.py <task> remove",
                   "close.py <closed-folder> restore"):
        assert needed in stop, "the close stop says nothing of %s" % needed


def test_router_outbound_rule_names_the_close_removal():
    router = open(os.path.join(SKILL_DIR, "SKILL.md"), encoding="utf-8").read()
    rule = router.split("- **Outbound needs a yes.**", 1)[1].split("\n- ", 1)[0]
    assert "removal of the task folder" in rule and "close stop" in rule and "`steps/close.md`" in rule
    remove_row = next(line for line in router.splitlines() if "`close.py <task> remove`" in line)
    assert "outbound" not in remove_row and "close stop" in remove_row


def test_close_steps_preview_before_archive():
    steps = open(os.path.join(SKILL_DIR, "steps", "close.md"), encoding="utf-8").read()
    numbered = [s for s in steps.split("\n") if s[:1].isdigit() and ". " in s[:4]]

    def step_of(text):
        found = [i for i, s in enumerate(numbered) if text in s]
        assert found, "steps/close.md names no %s" % text
        return found[0]
    check, preview, archive = (step_of("close.py <task> %s" % c) for c in ("check", "preview", "archive"))
    assert check < preview < archive, "steps/close.md runs the check, then preview, then archive"
    between = numbered[preview:archive + 1]
    assert any("yes" in s for s in between), "steps/close.md archives without asking for the user's yes"
    assert "--exclude" in numbered[archive], "steps/close.md does not pass the preview's globs to archive"


# The Aha extension only adds to the steps: it repeats no base rule and has a section per step.
def aha_sections():
    """{heading: body} of each `## ` section of extensions/aha/aha.md."""
    from pathlib import Path
    text = Path(SKILL_DIR, "extensions", "aha", "aha.md").read_text(encoding="utf-8")
    return dict(part.split("\n", 1) for part in text.split("\n## ")[1:])


def test_aha_extension_adds_no_ground_rules():
    sections = aha_sections()
    assert not [h for h in sections if h.lower().startswith("ground rules")], "aha.md repeats the base Ground rules"
    assert "Recognising" not in sections, "aha.md repeats the miss rule of SKILL.md Extensions"


def test_aha_extension_sections_name_steps():
    steps = {f[:-3] for f in os.listdir(os.path.join(SKILL_DIR, "steps")) if f.endswith(".md")}
    stray = [h for h in aha_sections() if h.split()[0].lower() not in steps]
    assert not stray, "aha.md sections that name no step: %s" % stray


def test_aha_finish_conclusion_stays_with_the_owner():
    finish = aha_sections()["finish"]
    assert "**outbound**" in finish and "names no judge category" in finish and "in every mode" in finish
    assert "judge category `" not in finish
    assert "no PR link" in finish and "The PR link" not in finish


def test_no_file_names_aha_comment():
    """A story comment waiting on an answer is a pending item: no script knows an `aha_comment` kind."""
    from pathlib import Path
    named = [str(p.relative_to(SKILL_DIR)) for p in Path(SKILL_DIR).rglob("*")
             if p.suffix in (".md", ".yaml", ".py") and p.name != "test_task.py"
             and "aha_comment" in p.read_text(encoding="utf-8")]
    assert not named, "files naming aha_comment: %s" % named
