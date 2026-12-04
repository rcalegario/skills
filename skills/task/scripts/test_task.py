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
from test_status import ACS, D01, D02, MAIN_README, V01, open_items, requirements, write  # noqa: E402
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


def test_close_stamps_the_pending_item(folder):
    run(folder, "new", "pending", "--with", "ana", "--action", "Ask")
    assert run(folder, "close", "P-1", "--link", "https://example.com/c/1") == 0
    p = load(folder, "pending.yaml")[0]
    assert (p["status"], str(p["closed"]), p["link"]) == ("done", TODAY, "https://example.com/c/1")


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
    assert status.Task(str(folder)).step()["reason"] != "brief.md has no sources"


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


# ---------------------------------------------------------------- the generated blocks of the brief

HAND = "---\ncode: BRIEF\ndate: 2026-11-12\n---\n\n# b\n" + requirements(REQUIREMENTS) + "\n## BRIEF-3 Path\n\nSteps.\n\n## BRIEF-4 Open items\n\n- Follow-up by hand.\n"


def block_of(root):
    return status.generated_block(text(root, "brief.md"), "open-items")


def test_open_items_block_follows_decisions_and_pending(folder):
    write(folder, "brief.md", HAND)
    assert run(folder, "new", "pending", "--with", "PO,me", "--action", "Ask for the snapshot") == 0
    assert block_of(folder) == "**PO**\n- P-1 (pending) Ask for the snapshot\n\n**me**\n- P-1 (pending) Ask for the snapshot"
    assert run(folder, "new", "decision", "lock", "--title", "Lock", "--question", "Which?",
               "--born-from", "D-01", "--discuss-with", "me") == 0
    assert block_of(folder) == ("**PO**\n- P-1 (pending) Ask for the snapshot\n\n"
                                "**me**\n- D-02 (open) Lock\n- P-1 (pending) Ask for the snapshot")
    assert run(folder, "new", "validation", "lock", "--title", "Lock holds", "--how", "Two clones",
               "--expected", "Second fails", "--decides", "D-02") == 0
    assert "- D-02 (open) Lock - awaiting spike V-02" in block_of(folder)
    assert run(folder, "decide", "D-02", "--decision", "A file lock", "--proposed") == 0
    assert "- D-02 (proposed) Lock - awaiting spike V-02" in block_of(folder)
    assert run(folder, "validate", "V-02", "--status", "passed", "--evidence", "Seen") == 0
    assert run(folder, "decide", "D-02", "--decision", "A file lock", "--why", "Spike V-02") == 0
    assert run(folder, "close", "P-1") == 0
    assert block_of(folder) == status.NOTHING_OPEN


def test_open_items_block_is_inserted_under_brief_4(folder):
    write(folder, "brief.md", HAND)
    assert run(folder, "sync") == 0
    assert text(folder, "brief.md") == HAND.replace(
        "## BRIEF-4 Open items\n\n",
        "## BRIEF-4 Open items\n\n<!-- task:generated open-items -->\n%s\n<!-- /task:generated -->\n\n"
        % status.NOTHING_OPEN)
    before = text(folder, "brief.md")
    assert run(folder, "sync") == 0
    assert text(folder, "brief.md") == before


def test_open_items_sync_keeps_the_hand_text_byte_for_byte(folder):
    head = HAND.replace("\n", "\r\n").replace("Steps.", "Steps é não.  ") + "\r\n"
    tail = "\r\n\r\nNotes out of scope, no final newline"
    stale = "<!-- task:generated open-items -->\r\n**x**\r\n- D-09 (open) gone\r\n<!-- /task:generated -->"
    (folder / "brief.md").write_bytes((head + stale + tail).encode("utf-8"))
    assert run(folder, "new", "pending", "--with", "PO", "--action", "Ask") == 0
    data = (folder / "brief.md").read_bytes().decode("utf-8")
    assert data.startswith(head) and data.endswith(tail)
    assert data[len(head):len(data) - len(tail)] == (
        "<!-- task:generated open-items -->\r\n**PO**\r\n- P-1 (pending) Ask\r\n<!-- /task:generated -->")


def test_open_items_without_brief_4_heading_or_brief(folder, capsys):
    no_heading = HAND.split("## BRIEF-4")[0]
    write(folder, "brief.md", no_heading)
    assert run(folder, "sync") == 1
    assert text(folder, "brief.md") == no_heading
    assert "FAIL: brief.md: no BRIEF-4 heading to hold the open-items block" in capsys.readouterr().out
    (folder / "brief.md").unlink()
    assert run(folder, "sync") == 0
    assert not (folder / "brief.md").exists()


def test_open_items_block_is_inserted_with_the_brief_line_endings(folder):
    crlf = HAND.replace("\n", "\r\n")
    (folder / "brief.md").write_bytes(crlf.encode("utf-8"))
    assert run(folder, "sync") == 0
    assert (folder / "brief.md").read_bytes().decode("utf-8") == crlf.replace(
        "## BRIEF-4 Open items\r\n\r\n",
        "## BRIEF-4 Open items\r\n\r\n<!-- task:generated open-items -->\r\n%s\r\n<!-- /task:generated -->\r\n\r\n"
        % status.NOTHING_OPEN)


def test_open_items_block_is_inserted_under_a_heading_at_the_end(folder):
    head = HAND.split("## BRIEF-4")[0]
    (folder / "brief.md").write_bytes((head + "## BRIEF-4 Open items").encode("utf-8"))
    assert run(folder, "sync") == 0
    assert text(folder, "brief.md") == (head + "## BRIEF-4 Open items\n\n<!-- task:generated open-items -->\n%s\n"
                                        "<!-- /task:generated -->\n" % status.NOTHING_OPEN)


def test_open_items_markers_on_one_line_are_rewritten(folder):
    write(folder, "brief.md", HAND.replace("- Follow-up by hand.\n",
                                           "<!-- task:generated open-items --><!-- /task:generated -->\n"))
    assert run(folder, "sync") == 0
    assert block_of(folder) == status.NOTHING_OPEN
    assert text(folder, "brief.md").endswith(
        "<!-- task:generated open-items -->\n%s\n<!-- /task:generated -->\n" % status.NOTHING_OPEN)


def requirements_of(root):
    return status.generated_block(text(root, "brief.md"), "requirements")


def test_requirements_block_follows_acs(folder):
    write(folder, "brief.md", HAND)
    write(folder, "acs.yaml", ACS + "- id: X-1\n  text: \"Beyond the base text\"\n  requirements:\n"
          "    - id: X-1.1\n      text: \"kept\"\n      decision: D-01\n      validations: [V-01]\n")
    assert run(folder, "sync") == 0
    assert requirements_of(folder) == REQUIREMENTS + "\n- **X-1** Beyond the base text\n  - X-1.1 (D-01) kept"
    write(folder, "acs.yaml", ACS.replace("a separate template exists", "a template exists"))
    assert run(folder, "new", "pending", "--with", "PO", "--action", "Ask") == 0
    assert requirements_of(folder) == REQUIREMENTS.replace("a separate template exists", "a template exists")


def test_requirements_block_is_inserted_under_brief_2(folder):
    synced = HAND.replace("## BRIEF-4 Open items\n\n", "## BRIEF-4 Open items\n\n" + open_items(status.NOTHING_OPEN)
                          .split("\n\n", 1)[1] + "\n")
    bare = synced.replace(requirements(REQUIREMENTS), "\n## BRIEF-2 Target\n\nWhere it departs, by hand.\n")
    write(folder, "brief.md", bare)
    assert run(folder, "sync") == 0
    assert text(folder, "brief.md") == synced.replace(
        "<!-- /task:generated -->\n\n## BRIEF-3", "<!-- /task:generated -->\n\nWhere it departs, by hand.\n\n## BRIEF-3", 1)
    crlf = bare.replace("\n", "\r\n")
    (folder / "brief.md").write_bytes(crlf.encode("utf-8"))
    assert run(folder, "sync") == 0
    data = (folder / "brief.md").read_bytes().decode("utf-8")
    assert data == crlf.replace("## BRIEF-2 Target\r\n\r\n", "## BRIEF-2 Target\r\n\r\n<!-- task:generated requirements -->\r\n"
                                + REQUIREMENTS.replace("\n", "\r\n") + "\r\n<!-- /task:generated -->\r\n\r\n")


def test_requirements_without_brief_2_heading(folder, capsys):
    no_heading = HAND.replace(requirements(REQUIREMENTS), "").replace("- Follow-up by hand.\n", "")
    write(folder, "brief.md", no_heading)
    assert run(folder, "sync") == 1
    assert requirements_of(folder) is None and "## BRIEF-2" not in text(folder, "brief.md")
    assert status.generated_block(text(folder, "brief.md"), "open-items") == status.NOTHING_OPEN
    assert "FAIL: brief.md: no BRIEF-2 heading to hold the requirements block" in capsys.readouterr().out


def test_sync_never_deletes_text_after_a_block_without_its_end_marker(folder, capsys):
    broken = HAND.replace("<!-- /task:generated -->\n\n## BRIEF-3", "\nBy hand.\n\n## BRIEF-3", 1)
    broken = broken.replace("- Follow-up by hand.\n", open_items(status.NOTHING_OPEN).split("\n\n", 1)[1])
    write(folder, "brief.md", broken)
    assert run(folder, "sync") == 1
    assert text(folder, "brief.md") == broken
    assert "FAIL: brief.md: block requirements has no end marker (fix it by hand)" in capsys.readouterr().out


def test_sync_inserts_both_blocks_into_a_brief_with_neither(folder):
    bare = HAND.replace(requirements(REQUIREMENTS), "\n## BRIEF-2 Target\n")
    want = HAND.replace("## BRIEF-4 Open items\n\n", "## BRIEF-4 Open items\n\n" + open_items(status.NOTHING_OPEN)
                        .split("\n\n", 1)[1] + "\n")
    for nl in ("\n", "\r\n"):
        (folder / "brief.md").write_bytes(bare.replace("\n", nl).encode("utf-8"))
        assert run(folder, "sync") == 0
        assert (folder / "brief.md").read_bytes().decode("utf-8") == want.replace("\n", nl)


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


def test_feedback_step_records_a_round_feature():
    record = feedback_steps()[3]
    assert "flow.py new <F-id>-pr<n>-comments" in record and "--stage-reviews" in record
    assert "`<F-id>-pr<n>-comments-2`" in record
    assert "--source pr-comment --comment-id <id>" in record and "number at the end of its `url`" in record
    assert "--source ci" in record
    triage = feedback_steps()[4]
    assert "**review** format" in triage and "--action fix --task T<n>" in triage


def test_feedback_step_sends_only_outbound():
    steps = feedback_steps()
    sends = [n for n, body in steps.items() if re.search(r"push|thread_action\.py|gh pr comment", body)]
    assert sends and all("**outbound**" in steps[n] for n in sends), sends
    assert "locally" in steps[5] and "**outbound**" not in steps[5]
    last = steps[max(steps)]
    assert "flow.py finish <round>" in last and "journal" in last and "--commit" in last


def test_merge_reads_an_open_pr_before_stopping():
    text = open(os.path.join(SKILL_DIR, "steps", "finish.md"), encoding="utf-8").read()
    merge = text.split("## merge\n", 1)[1].split("\n## ", 1)[0]
    assert "reviewDecision" not in merge
    reads = [merge.index(r) for r in ("gh pr view <n> --json mergeStateStatus", "gh pr checks <n>",
                                      "fetch_comments.py --pr <n>")]
    to_feedback, stop = merge.index("go to `steps/feedback.md`"), merge.index("waits on its reviewer: say so and stop")
    assert max(reads) < to_feedback < stop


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


def test_router_names_every_close_command():
    import close as close_cli
    router = open(os.path.join(SKILL_DIR, "SKILL.md"), encoding="utf-8").read()
    sub = next(a for a in close_cli.build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    folder = {"restore": "<closed-folder>"}  # restore runs on the closed folder, once the task folder is gone
    absent = sorted(c for c in sub.choices if "`close.py %s %s" % (folder.get(c, "<task>"), c) not in router)
    assert not absent, "the router names no `close.py <task|closed-folder> <command>` for %s" % absent
    spans = re.findall(r"`(close\.py [^`]*)`", router)
    top = {o for a in close_cli.build_parser()._actions for o in a.option_strings if o not in ("-h", "--help")}
    absent = sorted(o for o in top if not any(re.search(re.escape(o) + r"(\s|\]|$)", s) for s in spans))
    assert not absent, f"the router names no `close.py ...` with {absent}"
    steps = open(os.path.join(SKILL_DIR, "steps", "close.md"), encoding="utf-8").read()
    first = steps.split("\n1. ", 1)[1].split("\n", 1)[0]
    assert "close.py <task> check" in first, "steps/close.md does not start with the check"


def test_close_steps_write_before_remove():
    steps = open(os.path.join(SKILL_DIR, "steps", "close.md"), encoding="utf-8").read()
    numbered = steps.split("\n1. ", 1)[1]
    order = [numbered.index("close.py <task> %s" % c) for c in ("archive", "write", "remove")]
    assert order == sorted(order), "steps/close.md runs archive, write and remove out of order"
    between = numbered[order[1]:order[2]]
    for needed in ("TODO", "Summary", "Lessons", "commit", "**outbound**"):
        assert needed in between, "steps/close.md says nothing of %s between write and remove" % needed
    run_remove = numbered.rindex("close.py <task> remove")  # the step that runs it, after the one that asks
    remove_step = numbered[numbered.rindex("\n", 0, run_remove):run_remove]
    assert "Only after that yes" in remove_step, "steps/close.md runs remove without waiting for the yes"
    preview_step = numbered[numbered.index("close.py <task> preview"):numbered.index("\n4. ")]
    assert "BRIEF-4" in preview_step and "follow-up" in preview_step, \
        "steps/close.md does not list the proposed follow-ups with the preview"
    assert "current state of the project" in preview_step and "task.py <task> close P-n" in preview_step, \
        "steps/close.md does not check the open items against the project before carrying them on"
    assert "close.py <closed-folder> restore" in steps
    for doc, names in (("docs/close.md", ("<task> write", "<task> remove", "<closed-folder> restore")),
                       ("reference/format.md", ("closed.md", "follow-ups.yaml", "manifest.yaml", "files.zip"))):
        text = open(os.path.join(SKILL_DIR, *doc.split("/")), encoding="utf-8").read()
        assert all(n in text for n in names), "%s leaves out one of %s" % (doc, names)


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
    lines = [line for line in sections["Recognising"].splitlines() if line.strip()]
    assert len(lines) == 1, "Recognising holds more than the ask on a miss: %s" % lines
    assert "<PREFIX>" not in lines[0], "Recognising repeats the id shape of SKILL.md Extensions"


def test_aha_extension_sections_name_steps():
    steps = {f[:-3] for f in os.listdir(os.path.join(SKILL_DIR, "steps")) if f.endswith(".md")}
    stray = [h for h in aha_sections() if h.split()[0].lower() not in steps and h != "Recognising"]
    assert not stray, "aha.md sections that name no step: %s" % stray


def test_no_file_names_aha_comment():
    """A story comment waiting on an answer is a pending item: no script knows an `aha_comment` kind."""
    from pathlib import Path
    named = [str(p.relative_to(SKILL_DIR)) for p in Path(SKILL_DIR).rglob("*")
             if p.suffix in (".md", ".yaml", ".py") and p.name != "test_task.py"
             and "aha_comment" in p.read_text(encoding="utf-8")]
    assert not named, "files naming aha_comment: %s" % named
