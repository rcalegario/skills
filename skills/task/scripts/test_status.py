"""Tests for status.py. Run: python -m pytest <skill-dir>/scripts -q"""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import status  # noqa: E402

ACS = """\
- id: AC-1
  text: "The build produces a template."
  status: decided
  requirements:
    - id: AC-1.1
      text: "a separate template exists"
      status: decided
      decision: D-01
      validations: [V-01]
"""

DECIDING = ACS.replace("status: decided", "status: deciding")   # while a child decision is open

D01 = """\
id: D-01
title: "Where the template comes from"
status: decided
date: 2026-11-12
born_from: []
discuss_with: [PO]
question: |
  Which build makes it?
decision: |
  The base build.
why: |
  - Simplest.
options:
  - name: "Base build"
    status: chosen
"""

D02 = """\
id: D-02
title: "Template name"
status: open
born_from: [D-01]
discuss_with: [team]
question: |
  Which prefix?
"""

V01 = """\
id: V-01
title: "Template published"
status: pending
how: |
  Look in vCenter.
"""

FEATURE = """\
id: F1.1-template
title: Template
size: M
status: {status}
story:
  decisions: [D-01]
  validations: [V-01]
"""


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def task(tmp_path):
    write(tmp_path, "acs.yaml", ACS)
    write(tmp_path, "decisions/D-01-source.yaml", D01)
    write(tmp_path, "validations/V-01-published.yaml", V01)
    write(tmp_path, "journal.yaml", "- id: J-001\n  date: 2026-11-12\n  type: decision\n  text: x\n  refs: [D-01]\n")
    write(tmp_path, "pending.yaml", "[]\n")
    return tmp_path


def run(root, *args):
    return status.main([str(root)] + list(args))


def loaded(root):
    t = status.Task(str(root))
    t.check()
    return t


def test_clean_folder_passes(task, capsys):
    assert run(task, "--all") == 0
    out = capsys.readouterr().out
    assert "| AC-1.1 | decided |" in out


def test_default_report_is_compact(task, capsys):
    write(task, ".specs/features/F1.1-template/feature.yaml", FEATURE.format(status="building"))
    run(task)
    lines = capsys.readouterr().out.splitlines()
    assert lines[2] == "Items 0/1 concluded · Requirements 0/1 concluded · Features 0/1 done"
    assert lines[3:6] == ["# Open", "- AC-1.1 (decided): F1.1-template is building", "- F1.1-template (building)"]
    assert not any(line.startswith("|") for line in lines)


def test_summary_lists_pr_features_apart(task, capsys):
    write(task, ".specs/features/F1.1-template/feature.yaml", FEATURE.format(status="building"))
    write(task, ".specs/features/m1-pr/feature.yaml", "id: m1-pr\ntitle: M1 PR\nsize: S\nstatus: review\nkind: pr\n")
    write(task, ".specs/features/final-pr/feature.yaml",
          "id: final-pr\ntitle: Final PR\nsize: S\nstatus: approved\nkind: pr\n")
    run(task)
    lines = capsys.readouterr().out.splitlines()
    assert lines[2] == "Items 0/1 concluded · Requirements 0/1 concluded · Features 0/1 done"
    assert lines[3] == "PRs: final-pr (approved), m1-pr (review)"
    assert not [line for line in lines if line.startswith("- ") and "-pr" in line]


def test_default_report_groups_repeated_warnings(task, capsys):
    for v in ("V-02", "V-03"):
        write(task, "validations/%s-extra.yaml" % v, V01.replace("V-01", v))
    run(task)
    lines = capsys.readouterr().out.splitlines()
    block = lines[lines.index("# Warnings") + 1:lines.index("No failures.") - 1]
    assert block == ["- V-02, V-03: proves no requirement"]
    run(task, "--all")
    out = capsys.readouterr().out
    assert "\n# Warnings\n\n" in out
    assert "- V-02: proves no requirement\n" in out and "- V-03: proves no requirement\n" in out


def test_open_child_moves_requirement_back_to_deciding(task):
    write(task, "decisions/D-02-name.yaml", D02)
    write(task, "acs.yaml", DECIDING)
    t = loaded(task)
    assert t.req_status({"id": "AC-1.1", "decision": "D-01", "validations": ["V-01"]}) == "deciding"
    assert not t.failures


def test_status_climbs_with_feature_done_and_validation_passed(task):
    write(task, ".specs/features/F1.1-template/feature.yaml", FEATURE.format(status="building"))
    req = {"id": "AC-1.1", "decision": "D-01", "validations": ["V-01"]}
    assert loaded(task).req_status(req) == "decided"
    write(task, ".specs/features/F1.1-template/feature.yaml", FEATURE.format(status="done"))
    assert loaded(task).req_status(req) == "built"
    write(task, "validations/V-01-published.yaml",
          V01.replace("status: pending", "status: passed\ndate: 2026-11-13\nevidence: |\n  Seen."))
    assert loaded(task).req_status(req) == "concluded"


def test_decision_without_code_skips_the_feature_step(task):
    write(task, "decisions/D-01-source.yaml", D01 + "needs_code: false\n")
    assert loaded(task).req_status({"id": "AC-1.1", "decision": "D-01", "validations": ["V-01"]}) == "built"


@pytest.mark.parametrize("rel,text,expected", [
    ("decisions/D-02-name.yaml", D02.replace("born_from: [D-01]", "born_from: []"), "D-02: orphan"),
    ("decisions/D-02-name.yaml", D02.replace("born_from: [D-01]", "born_from: [D-09]"), "cites D-09"),
    ("decisions/D-03-x.yaml", D02, "does not start with its id D-02"),
    ("decisions/D-02-name.yaml", D02.replace("status: open", "status: maybe"), "D-02: status must be"),
    ("decisions/D-02-name.yaml", D02.replace("status: open", "status: superseded"), "superseded needs"),
    ("acs.yaml", ACS.replace("decision: D-01", "decision: [D-01, D-01]"), "it takes one root"),
    ("acs.yaml", ACS.replace("validations: [V-01]", "validations: []"), "requirement without a validation"),
    ("pending.yaml", "- id: P-1\n  with: [PO]\n  action: Ask\n  status: done\n", "P-1: status done needs 'closed'"),
    ("validations/V-01-published.yaml", V01.replace("status: pending", "status: passed"), "needs 'date' and 'evidence'"),
])
def test_failures(task, rel, text, expected):
    write(task, rel, text)
    assert any(expected in f for f in loaded(task).failures), loaded(task).failures


FOLLOW_UP = "- id: FU-1\n  text: Split the archive\n  refs: [D-01]\n  status: open\n  closed: null\n"


@pytest.mark.parametrize("rel,text,expected", [
    ("follow-ups.yaml", FOLLOW_UP.replace("id: FU-1", "ref: x"), "follow-ups.yaml: every entry needs an 'id'"),
    ("follow-ups.yaml", FOLLOW_UP * 2, "follow-ups.yaml: id FU-1 is duplicated"),
    ("follow-ups.yaml", FOLLOW_UP.replace("Split the archive", "''"), "FU-1: needs 'text'"),
    ("follow-ups.yaml", FOLLOW_UP.replace("status: open", "status: later"),
     "FU-1: status must be one of open, done, dropped"),
    ("follow-ups.yaml", FOLLOW_UP.replace("status: open", "status: done"), "FU-1: status done needs 'closed'"),
    ("follow-ups.yaml", FOLLOW_UP.replace("status: open", "status: dropped"), "FU-1: status dropped needs 'closed'"),
    ("follow-ups.yaml", FOLLOW_UP.replace("[D-01]", "D-01"), "follow-ups.yaml: FU-1 refs must be a list ([D-01])"),
    ("follow-ups.yaml", FOLLOW_UP.replace("D-01", "D-09"), "follow-ups.yaml: cites D-09, which does not exist"),
    ("context/now.md", "See FU-2.\n", "context/now.md: cites FU-2, which does not exist"),
])
def test_follow_ups_file_is_checked(task, rel, text, expected):
    write(task, "follow-ups.yaml", FOLLOW_UP)
    write(task, "context/cites.md", "See FU-1.\n")
    assert not loaded(task).failures
    write(task, rel, text)
    assert expected in loaded(task).failures, loaded(task).failures


@pytest.mark.parametrize("option", [[], ["--all"]])
@pytest.mark.parametrize("text, failure, line", [
    (FOLLOW_UP.replace("text: Split the archive", "note: x"), "FU-1: needs 'text'", "- FU-1 (no text)"),
    (FOLLOW_UP.replace("id: FU-1", "ref: x"), "follow-ups.yaml: every entry needs an 'id'", "- (no id) Split the archive"),
])
def test_an_incomplete_follow_up_is_reported(task, capsys, text, failure, line, option):
    write(task, "follow-ups.yaml", text)
    assert status.main([str(task), *option]) == 1
    out = capsys.readouterr().out
    assert failure in out and line in out.splitlines()


def test_cycle_in_born_from(task):
    write(task, "decisions/D-01-source.yaml", D01.replace("born_from: []", "born_from: [D-02]"))
    write(task, "decisions/D-02-name.yaml", D02)
    assert any("cycle" in f for f in loaded(task).failures)


def test_context_section_ids_are_known(task):
    write(task, "context/now.md", "---\ncode: NOW\n---\n\n## NOW-1 Firewall\n\n### NOW-1.2 Docker\n")
    write(task, "decisions/D-01-source.yaml", D01 + "context: [NOW-1.2]\n")
    assert not loaded(task).failures
    write(task, "decisions/D-01-source.yaml", D01 + "context: [NOW-7]\n")
    assert any("cites NOW-7" in f for f in loaded(task).failures)


def test_gate_plan_blocks_open_and_warns_proposed(task, capsys):
    write(task, "decisions/D-02-name.yaml", D02)
    write(task, "acs.yaml", DECIDING)
    assert run(task, "--gate", "plan") == 1
    write(task, "decisions/D-02-name.yaml", D02.replace("status: open", "status: proposed"))
    assert run(task, "--gate", "plan") == 0
    assert "D-02 is proposed" in capsys.readouterr().out


def test_gate_plan_lists_a_proposed_decision_in_the_roadmap_stop(task, capsys):
    write(task, "decisions/D-02-name.yaml", "id: D-02\ntitle: N\nstatus: proposed\ndecision: A\nborn_from: [D-01]\n"
                                            "discuss_with: [me]\nquestion: Q?\n")
    run(task, "--gate", "plan")
    warned = [line for line in capsys.readouterr().out.splitlines() if "gate plan: D-02 is proposed" in line]
    assert len(warned) == 1 and "list it in the roadmap stop" in warned[0] and "BRIEF" not in warned[0]


def test_gate_pr_needs_concluded_or_pr_note(task):
    assert run(task, "--gate", "pr") == 1
    write(task, "acs.yaml", ACS.replace('  text: "The build', '  pr_note: |\n    Proven in the E2E.\n  text: "The build'))
    assert run(task, "--gate", "pr") == 0


def test_pr_notes_skip_inactive_decisions(task, capsys):
    write(task, "decisions/D-01-source.yaml", D01 + "pr_note: |\n  Uses the base build.\n")
    write(task, "decisions/D-02-name.yaml",
          D02.replace("status: open", "status: dropped") + "pr_note: |\n  Old note.\n")
    assert run(task, "--pr-notes") == 0
    out = capsys.readouterr().out
    assert "Uses the base build." in out and "Old note." not in out


def test_agenda_groups_open_items_by_person(task, capsys):
    write(task, "decisions/D-02-name.yaml", D02)
    write(task, "pending.yaml", "- id: P-1\n  with: [payments-api]\n  action: Share the script\n  refs: [D-01]\n  status: open\n")
    run(task)
    out = capsys.readouterr().out
    assert "**team**\n- D-02 (open)" in out
    assert "**payments-api**\n- P-1 (pending) Share the script" in out


def test_open_follow_ups_are_listed_apart(task, capsys):
    write(task, "pending.yaml", "- id: P-1\n  with: [PO]\n  action: Ask\n  status: open\n")
    ended = FOLLOW_UP.replace("FU-1", "FU-2").replace("status: open\n  closed: null", "status: done\n  closed: 2026-11-12")
    write(task, "follow-ups.yaml", FOLLOW_UP + ended)
    for args in ((), ("--all",)):
        assert run(task, *args) == 0
        agenda, _, rest = capsys.readouterr().out.partition("# Follow-ups\n")
        assert "- P-1 (pending) Ask" in agenda and "FU-" not in agenda
        assert [line for line in rest.splitlines() if line.startswith("- FU-")] == ["- FU-1 Split the archive"]
    _, data = json_of(task, capsys)
    assert data["follow_ups"] == [
        {"id": "FU-1", "text": "Split the archive", "refs": ["D-01"], "status": "open", "closed": None}]
    write(task, "follow-ups.yaml", ended)
    run(task)
    assert "# Follow-ups" not in capsys.readouterr().out


README = """\
---
id: metrics-base-image
repos:
  - name: iac
    origin: ~/projects/iac
    worktree: repos/iac
    branch: feat/metrics-base-image
---

# metrics-base-image
"""


def test_feature_repo_must_be_in_readme(task):
    write(task, "README.md", README)
    write(task, ".specs/features/F1.1-template/feature.yaml", FEATURE.format(status="building") + "repo: other\n")
    assert any("repo 'other' is not in the README repos" in f for f in loaded(task).failures)
    write(task, ".specs/features/F1.1-template/feature.yaml", FEATURE.format(status="building") + "repo: iac\n")
    assert not loaded(task).failures


def test_worktree_contents_are_not_scanned(task):
    write(task, "repos/iac/docs/notes.md", "See D-99 and AC-42.\n")
    assert not loaded(task).failures


SPIKE = """\
id: V-02
title: "Spike: which build path"
status: pending
where: clone
decides: [D-02]
how: |
  Try both paths.
"""

ROADMAP = """\
vision: x
milestones:
  - id: M1
    title: M
    status: planned
    outcome: o
    features:
      - id: F1.2
        title: Name step
        status: planned
        goal: g
        done_when: d
        decisions: [D-02]
        blocked_by: []
"""


def test_spike_proves_no_requirement_and_raises_no_warning(task):
    write(task, "decisions/D-02-name.yaml", D02.replace("status: open", "status: proposed"))
    write(task, "validations/V-02-spike.yaml", SPIKE)
    write(task, "acs.yaml", DECIDING)
    t = loaded(task)
    assert not t.failures
    assert not any("V-02" in w for w in t.warnings)
    write(task, "acs.yaml", DECIDING.replace("validations: [V-01]", "validations: [V-01, V-02]"))
    assert any("lists spike V-02" in f for f in loaded(task).failures)


def test_spike_must_name_existing_decision(task):
    write(task, "validations/V-02-spike.yaml", SPIKE)
    assert any("decides D-02, which does not exist" in f for f in loaded(task).failures)


@pytest.mark.parametrize("spike_status,blocked", [("pending", True), ("failed", True), ("passed", False)])
def test_decision_cannot_be_decided_before_its_spike(task, spike_status, blocked):
    decided = D02.replace("status: open", "status: decided") + "decision: |\n  x\nwhy: |\n  V-02.\n"
    write(task, "decisions/D-02-name.yaml", decided)
    extra = "\ndate: 2026-11-13\nevidence: |\n  Ran.\n" if spike_status != "pending" else ""
    write(task, "validations/V-02-spike.yaml", SPIKE.replace("status: pending", "status: " + spike_status + extra))
    assert any("decided while spike V-02" in f for f in loaded(task).failures) == blocked


def test_report_lists_spikes_and_agenda_waits(task, capsys):
    write(task, "decisions/D-02-name.yaml", D02.replace("status: open", "status: proposed"))
    write(task, "validations/V-02-spike.yaml", SPIKE)
    write(task, ".specs/roadmap.yaml", ROADMAP)
    run(task)
    out = capsys.readouterr().out
    assert "| V-02 | pending | clone | D-02 | F1.2 |" in out
    assert "- D-02 (proposed) Template name - awaiting spike V-02" in out


def test_gate_spec_blocks_feature_until_spike_passes(task, capsys):
    write(task, "decisions/D-02-name.yaml", D02.replace("status: open", "status: proposed"))
    write(task, "validations/V-02-spike.yaml", SPIKE)
    write(task, ".specs/roadmap.yaml", ROADMAP)
    write(task, "acs.yaml", DECIDING)
    assert run(task, "--gate", "spec", "--feature", "F1.2") == 1
    assert "F1.2 waits for spike V-02, which decides D-02" in capsys.readouterr().out
    write(task, "validations/V-02-spike.yaml",
          SPIKE.replace("status: pending", "status: passed\ndate: 2026-11-13\nevidence: |\n  Path A works."))
    write(task, "decisions/D-02-name.yaml",
          D02.replace("status: open", "status: decided") + "decision: |\n  A.\nwhy: |\n  V-02 passed.\n")
    write(task, "acs.yaml", ACS)
    assert run(task, "--gate", "spec", "--feature", "F1.2") == 0


def test_gate_spec_reads_story_decisions_and_unknown_feature(task, capsys):
    write(task, "decisions/D-02-name.yaml", D02)
    write(task, ".specs/features/F1.1-template/feature.yaml",
          FEATURE.format(status="specifying").replace("decisions: [D-01]", "decisions: [D-01, D-02]"))
    assert run(task, "--gate", "spec", "--feature", "F1.1") == 1
    assert "F1.1 links D-02, which is open" in capsys.readouterr().out
    assert run(task, "--gate", "spec", "--feature", "F9.9") == 1
    assert "F9.9 is neither in the roadmap" in capsys.readouterr().out


def test_note_ids_are_not_task_ids(task):
    write(task, "context/now.md", "---\ncode: NOW\n---\n\n## NOW-1 Build\n\nStep N-1 of the vendor guide.\n")
    assert run(task) == 0


def test_find_prints_where_an_id_is_defined(task, capsys):
    write(task, "context/now.md", "---\ncode: NOW\n---\n\n## NOW-1 Firewall\n\n### NOW-1.2 Docker\n")
    assert run(task, "--find", "NOW-1.2") == 0
    assert capsys.readouterr().out.strip() == "context/now.md:7"
    assert run(task, "--find", "NOW-1") == 0
    assert capsys.readouterr().out.strip() == "context/now.md:5"
    assert run(task, "--find", "D-01") == 0
    assert capsys.readouterr().out.strip() == "decisions/D-01-source.yaml:1"
    assert run(task, "--find", "AC-1.1") == 0
    assert capsys.readouterr().out.strip() == "acs.yaml:5"


def test_find_prints_every_definition(task, capsys):
    write(task, ".specs/features/F1.1-a/feature.yaml", "tasks:\n  - id: T1\n")
    write(task, ".specs/features/F1.2-b/feature.yaml", "tasks:\n  - id: T1\n")
    assert run(task, "--find", "T1") == 0
    assert capsys.readouterr().out.split() == [".specs/features/F1.1-a/feature.yaml:2",
                                               ".specs/features/F1.2-b/feature.yaml:2"]


def test_find_skips_the_checks(task, capsys):
    write(task, "README.md", "see D-77\n")
    assert run(task, "--find", "D-01") == 0
    assert capsys.readouterr().out.strip() == "decisions/D-01-source.yaml:1"


def test_find_unknown_id_fails(task, capsys):
    assert run(task, "--find", "D-99") == 1
    assert capsys.readouterr().out.strip() == "D-99 is not defined"


MAIN_README = README.replace("    branch: feat/metrics-base-image\n", "    branch: feat/metrics-base-image\n    main: true\n")


def test_legacy_readme_without_main_only_warns(task):
    write(task, "README.md", README)
    t = loaded(task)
    assert not t.failures
    assert any("no main repo" in w for w in t.warnings)


def test_main_repo_must_be_one_and_name_the_parent_folder(tmp_path):
    root = tmp_path / "iac" / "2026-11-15-1430-metrics-base-image"
    write(root, "README.md", MAIN_README)
    assert not loaded(root).failures
    wrong = tmp_path / "other" / "2026-11-15-1430-metrics-base-image"
    write(wrong, "README.md", MAIN_README)
    assert any("main repo 'iac'" in f for f in loaded(wrong).failures)
    two = MAIN_README.replace("---\n\n#", "  - name: api\n    origin: ~/projects/api\n    worktree: null\n    main: true\n---\n\n#")
    write(root, "README.md", two)
    assert any("exactly one main repo" in f for f in loaded(root).failures)


def test_dated_folder_name_is_checked(tmp_path):
    root = tmp_path / "iac" / "metrics-base-image"
    write(root, "README.md", MAIN_README)
    assert any("YYYY-MM-DD-HHMM-<slug>" in f for f in loaded(root).failures)


# ---------------------------------------------------------------- stored status

def failures(root):
    return loaded(root).failures


def test_requirement_and_item_need_a_stored_status(task):
    write(task, "acs.yaml", ACS.replace("      status: decided\n", ""))
    assert any("AC-1.1: no status" in f for f in failures(task))
    write(task, "acs.yaml", ACS.replace("  status: decided\n  requirements", "  requirements"))
    assert any("AC-1: no status" in f for f in failures(task))


def test_stored_status_must_match_the_computed_one(task):
    write(task, "acs.yaml", ACS.replace("      status: decided", "      status: concluded"))
    fails = failures(task)
    assert any("AC-1.1: status is concluded but" in f and "decided" in f and "task.py sync" in f for f in fails)


def test_stored_item_status_follows_its_requirements(task):
    write(task, "acs.yaml", ACS.replace("  status: decided\n  requirements", "  status: built\n  requirements"))
    assert any("AC-1: status is built but" in f for f in failures(task))


def test_stored_status_must_be_a_known_one(task):
    write(task, "acs.yaml", ACS.replace("      status: decided", "      status: finished"))
    assert any("AC-1.1: status must be one of" in f for f in failures(task))


def test_dropped_item_needs_no_computed_status(task):
    write(task, "acs.yaml", ACS + "\n- id: X-1\n  text: extra\n  status: dropped\n  requirements: []\n")
    assert not failures(task)


def test_status_follows_the_decisions_in_the_stored_file(task):
    write(task, "decisions/D-02-name.yaml", D02)
    assert any("AC-1.1: status is decided but" in f and "deciding" in f for f in failures(task))


ROAD = """\
vision: x
milestones:
  - id: M1
    title: M
    status: {m}
    outcome: o
    features:
      - id: F1.1
        title: Template
        status: {f}
        goal: g
        done_when: d
        blocked_by: []
"""


def test_roadmap_status_must_match_the_features(task):
    write(task, ".specs/features/F1.1-template/feature.yaml", (FEATURE + "roadmap: F1.1\n").format(status="building"))
    write(task, ".specs/roadmap.yaml", ROAD.format(m="building", f="building"))
    assert not failures(task)
    write(task, ".specs/roadmap.yaml", ROAD.format(m="building", f="planned"))
    assert any("F1.1: roadmap status is planned but" in f and "building" in f for f in failures(task))
    write(task, ".specs/roadmap.yaml", ROAD.format(m="planned", f="building"))
    assert any("M1: roadmap status is planned but" in f and "building" in f for f in failures(task))


def test_roadmap_without_status_fails(task):
    write(task, ".specs/roadmap.yaml", ROAD.format(m="planned", f="planned").replace("    status: planned\n", "", 1))
    assert any("M1: no roadmap status" in f for f in failures(task))


# ------------------------------------------------------------ judge.yaml

VERDICT = """\
- id: JV-001
  date: 2026-12-08
  stop: spec
  target: F1.1-template
  mode: shadow
  model: opus
  verdict: pass
  reason: "Follows D-01"
  signals: []
  notes: []
  user_answer: null
"""


def test_a_valid_judge_yaml_passes(task):
    write(task, "judge.yaml", VERDICT)
    assert failures(task) == []


@pytest.mark.parametrize("old, new, fault", [
    ("stop: spec", "stop: review", "JV-001: stop review is not one of spec, build-ask"),
    ("mode: shadow", "mode: maybe", "JV-001: mode maybe is not one of user, shadow, auto"),
    ("verdict: pass", "verdict: ok", "JV-001: verdict ok is not one of pass, pass-with-notes, escalate"),
    ("reason: \"Follows D-01\"", "reason: \"\"", "JV-001: reason must be a non-empty text"),
    ("  date: 2026-12-08\n", "", "JV-001: needs a date"),
    ("signals: []", "signals: [doubt]", "JV-001: signals must be empty unless the verdict is escalate"),
    ("verdict: pass", "verdict: escalate", "JV-001: escalate names no signal"),
    ("notes: []", "notes: [\"x\"]", "JV-001: pass has notes"),
])
def test_judge_yaml_entry_fails(task, old, new, fault):
    write(task, "judge.yaml", VERDICT.replace(old, new))
    assert any(f.startswith(fault) for f in failures(task)), failures(task)


@pytest.mark.parametrize("old, new, fault", [
    ("user_answer: null", "user_answer: yes", "JV-001: user_answer True is not one of None, agree, disagree"),
    ("user_answer: null", "user_answer: maybe", "JV-001: user_answer maybe is not one of None, agree, disagree"),
    ("user_answer: null", "user_answer: disagree", "JV-001: a disagreement needs its user_note"),
    ("user_answer: null", "user_answer: disagree\n  user_note: \"\"", "JV-001: a disagreement needs its user_note"),
    ("model: opus", "model: gpt", "JV-001: model gpt is not one of opus, sonnet, haiku"),
    ("  model: opus\n", "", "JV-001: model None is not one of opus, sonnet, haiku"),
])
def test_judge_yaml_user_answer_fails(task, old, new, fault):
    write(task, "judge.yaml", VERDICT.replace(old, new))
    assert any(f.startswith(fault) for f in failures(task)), failures(task)
    write(task, "judge.yaml", VERDICT.replace("user_answer: null", "user_answer: disagree\n  user_note: \"AC2\""))
    assert failures(task) == []


def test_judge_yaml_entry_fails_on_a_duplicated_id(task):
    write(task, "judge.yaml", VERDICT + "\n" + VERDICT)
    assert "judge.yaml: id JV-001 is duplicated" in failures(task)
    write(task, "judge.yaml", "- verdict: pass\n")
    assert "judge.yaml: every entry needs an 'id'" in failures(task)


def test_jv_ids_are_defined_by_judge_yaml(task):
    write(task, "judge.yaml", VERDICT.replace("Follows D-01", "Follows D-77 and JV-009"))
    write(task, "journal.yaml", "- id: J-001\n  date: 2026-11-12\n  type: spec\n  text: approved by the judge (JV-001)\n"
                                "  refs: [D-01, JV-001]\n")
    assert failures(task) == []
    write(task, "journal.yaml", "- id: J-001\n  date: 2026-11-12\n  type: spec\n  text: x\n  refs: [JV-002]\n")
    assert failures(task) == ["journal.yaml: cites JV-002, which does not exist"]


def test_judge_approval_needs_a_passing_spec_verdict(task):
    judged = FEATURE.format(status="building").replace(
        "story:", "roadmap: F1.1\napproved:\n  spec: 2026-12-08\n  tasks: 2026-12-08\n  by: {tasks: judge}\nstory:")
    write(task, ".specs/features/F1.1-template/feature.yaml", judged)
    fault = "F1.1-template: approved by the judge with no pass verdict on its spec in judge.yaml"
    assert fault in failures(task)
    passing = [VERDICT, VERDICT.replace("target: F1.1-template", "target: F1.1"),
               VERDICT.replace("verdict: pass\n", "verdict: pass-with-notes\n").replace("notes: []", "notes: [x]")]
    failing = [VERDICT.replace("stop: spec", "stop: findings"), VERDICT.replace("target: F1.1-template", "target: F1.2"),
               VERDICT.replace("verdict: pass\n", "verdict: escalate\n").replace("signals: []", "signals: [doubt]")]
    for entry in passing:
        write(task, "judge.yaml", entry)
        assert failures(task) == [], entry
    for entry in failing:
        write(task, "judge.yaml", entry)
        assert fault in failures(task), entry
    write(task, ".specs/features/F1.1-template/feature.yaml", judged.replace("roadmap: F1.1\n", ""))
    write(task, "judge.yaml", VERDICT.replace("target: F1.1-template", "target: None"))
    assert fault in failures(task)


# ------------------------------------------------------------ collect, --json, missing

def json_of(root, capsys):
    rc = run(root, "--json")
    return rc, json.loads(capsys.readouterr().out)


def req_of(data, rid):
    return next(r for r in data["requirements"] if r["id"] == rid)


def test_json_output_has_every_key_and_same_exit(task, capsys):
    rc, data = json_of(task, capsys)
    assert rc == 0
    assert set(data) == {"task", "step", "items", "requirements", "features", "roadmap",
                         "spikes", "agenda", "follow_ups", "warnings", "failures", "target"}
    assert data["items"][0]["id"] == "AC-1" and data["items"][0]["status"] == "decided"
    assert req_of(data, "AC-1.1")["status"] == "decided"
    write(task, "acs.yaml", ACS.replace("      status: decided\n", ""))
    rc, data = json_of(task, capsys)
    assert rc == 1
    assert any("AC-1.1: no status" in f for f in data["failures"])


def test_missing_names_what_blocks_each_status(task, capsys):
    # decided: D-01 needs code and no feature links it
    _, data = json_of(task, capsys)
    assert req_of(data, "AC-1.1")["missing"] == [
        {"kind": "feature", "id": None, "status": None, "who": [], "awaits": [], "text": "D-01 needs code and no feature links it"}]
    # decided: the linked feature is not done
    write(task, ".specs/features/F1.1-template/feature.yaml", FEATURE.format(status="building"))
    _, data = json_of(task, capsys)
    assert req_of(data, "AC-1.1")["missing"] == [
        {"kind": "feature", "id": "F1.1-template", "status": "building", "who": [], "awaits": [], "text": "F1.1-template is building"}]
    # built: the validation has not passed
    write(task, ".specs/features/F1.1-template/feature.yaml", FEATURE.format(status="done"))
    write(task, "acs.yaml", ACS.replace("status: decided", "status: built"))
    _, data = json_of(task, capsys)
    assert req_of(data, "AC-1.1")["missing"] == [
        {"kind": "validation", "id": "V-01", "status": "pending", "who": [], "awaits": [], "text": "V-01 is pending"}]
    # concluded: nothing
    write(task, "validations/V-01-published.yaml", V01.replace("status: pending", "status: passed"))
    write(task, "acs.yaml", ACS.replace("status: decided", "status: concluded"))
    _, data = json_of(task, capsys)
    assert req_of(data, "AC-1.1")["missing"] == []
    # deciding: the open child, with who decides and the spike it awaits
    write(task, "decisions/D-02-name.yaml", D02.replace("status: open", "status: proposed"))
    write(task, "validations/V-02-spike.yaml", SPIKE)
    write(task, "acs.yaml", DECIDING)
    _, data = json_of(task, capsys)
    assert req_of(data, "AC-1.1")["missing"] == [
        {"kind": "decision", "id": "D-02", "status": "proposed", "who": ["team"], "awaits": ["V-02"],
         "text": "D-02 is proposed (team), awaiting spike V-02"}]
    # discovery: no validation
    write(task, "acs.yaml", DECIDING.replace("      validations: [V-01]\n", "").replace("status: deciding", "status: discovery"))
    _, data = json_of(task, capsys)
    assert {"kind": "validation", "id": None, "status": None, "who": [], "awaits": [], "text": "no validation"} \
        in req_of(data, "AC-1.1")["missing"]


def test_report_missing_column(task, capsys):
    write(task, ".specs/features/F1.1-template/feature.yaml", FEATURE.format(status="building"))
    run(task, "--all")
    out = capsys.readouterr().out
    assert "| Requirement | Status | Root | Children | Not decided | Validations | Missing |" in out
    assert "| AC-1.1 | decided | D-01 | - | - | V-01 (pending) | F1.1-template is building |" in out
    write(task, ".specs/features/F1.1-template/feature.yaml", FEATURE.format(status="done"))
    write(task, "validations/V-01-published.yaml", V01.replace("status: pending", "status: passed"))
    write(task, "acs.yaml", ACS.replace("status: decided", "status: concluded"))
    run(task, "--all")
    assert "| AC-1.1 | concluded | D-01 | - | - | V-01 (passed) | - |" in capsys.readouterr().out


# ------------------------------------------------------------ step

BRIEF = "---\ncode: BRIEF\ntitle: b\ndate: {date}\n---\n\n# b\n"
README_WT = README.replace("name: iac", "name: skills").replace("worktree: repos/iac", "worktree: {wt}")


def stamp(root, date="2026-11-12", **groups):
    """Write a brief stamped with the task's current sources, a group overridden by a keyword."""
    digest = dict(status.sources_digest(str(root)), **groups)
    sources = "".join("  %s: \"%s\"\n" % (g, digest[g]) for g in status.SOURCE_GROUPS)
    write(root, "brief.md", BRIEF.format(date=date).replace("---\n\n#", "sources:\n%s---\n\n#" % sources))


def full_step(root):
    return loaded(root).step()


def step_of(root):
    """The step and its reason, as the CLI words them."""
    st = full_step(root)
    return {"step": st["step"], "reason": st["reason"]}


def blockers_of(root):
    return [(b["id"], b["kind"], b["state"]) for b in full_step(root)["blockers"]]


def at_build(task):
    """A task past plan, with feature F1.1 building."""
    write(task, ".specs/roadmap.yaml", ROAD.format(m="building", f="building"))
    write(task, ".specs/features/F1.1-template/feature.yaml", (FEATURE + "roadmap: F1.1\nrepo: skills\n").format(status="building"))
    write(task, "README.md", README_WT.format(wt="repos/skills"))


def test_step_follows_the_resume_order(task):
    assert step_of(task) == {"step": "plan", "reason": "no .specs/roadmap.yaml"}
    assert blockers_of(task) == [("roadmap.yaml", "roadmap", "missing")]
    write(task, "decisions/D-02-name.yaml", D02)
    write(task, "acs.yaml", DECIDING)
    assert step_of(task) == {"step": "decide", "reason": "D-02 is open"}
    assert blockers_of(task) == [("D-02", "decision", "open")]
    write(task, "decisions/D-02-name.yaml", D02.replace("status: open", "status: proposed"))
    write(task, "validations/V-02-spike.yaml", SPIKE)
    write(task, ".specs/roadmap.yaml", ROADMAP)
    assert step_of(task) == {"step": "spike", "reason": "V-02 blocks F1.2"}
    assert blockers_of(task) == [("V-02", "spike", "pending")]
    write(task, "decisions/D-02-name.yaml", D02.replace("status: open", "status: dropped"))
    write(task, "validations/V-02-spike.yaml", SPIKE.replace("status: pending", "status: dropped"))
    write(task, "acs.yaml", ACS)
    at_build(task)
    assert step_of(task) == {"step": "build", "reason": "F1.1-template is building"}
    assert blockers_of(task) == [("F1.1-template", "feature", "building")]
    write(task, ".specs/features/F1.1-template/feature.yaml", (FEATURE + "roadmap: F1.1\nrepo: skills\n").format(status="done"))
    write(task, ".specs/roadmap.yaml", ROAD.format(m="done", f="done"))
    assert step_of(task) == {"step": "review", "reason": "AC-1 is built and has no pr_note"}
    assert blockers_of(task) == [("AC-1", "item", "built")]
    write(task, "validations/V-01-published.yaml", V01.replace("status: pending", "status: passed"))
    assert step_of(task) == {"step": "pr", "reason": "F1.1-template has no PR"}
    assert blockers_of(task) == [("F1.1-template", "feature", "no-pr")]
    write(task, ".specs/features/F1.1-template/feature.yaml",
          (FEATURE + "roadmap: F1.1\nrepo: skills\npr: https://example.org/pr/1\n").format(status="done"))
    assert step_of(task) == {"step": "merge", "reason": "every feature has a PR; not merged: skills"}
    assert blockers_of(task) == [("skills", "repo", "unmerged")]
    write(task, "README.md", merged(README_WT.format(wt="repos/skills")))
    assert step_of(task) == {"step": "finish", "reason": "every repo is merged; worktrees remain: skills"}
    assert blockers_of(task) == [("skills", "repo", "worktree")]
    write(task, "README.md", README_WT.format(wt="null"))
    assert step_of(task) == {"step": "close", "reason": "no repo has a worktree"}
    assert full_step(task)["blockers"] == [] and turn_of(task) is True


def test_step_without_roadmap_follows_the_feature(task):
    """An S feature is made without a roadmap: once a feature.yaml exists, plan no longer holds."""
    write(task, "README.md", README_WT.format(wt="repos/skills"))
    small = FEATURE.replace("F1.1-template", "F1-small") + "repo: skills\n"
    write(task, ".specs/features/F1-small/feature.yaml", small.format(status="building"))
    assert step_of(task) == {"step": "build", "reason": "F1-small is building"}
    write(task, ".specs/features/F1-small/feature.yaml", small.format(status="done"))
    write(task, "validations/V-01-published.yaml", V01.replace("status: pending", "status: passed"))
    assert step_of(task) == {"step": "pr", "reason": "F1-small has no PR"}
    write(task, "README.md", merged(README_WT.format(wt="null")))
    assert step_of(task) == {"step": "close", "reason": "no repo has a worktree"}


def merged(readme):
    """`readme` with merged recorded on its last repo entry, the one before the closing ---."""
    return readme.replace("---\n\n#", "    merged: 2026-11-20\n---\n\n#")


def at_pr(task, pr=None, readme=None):
    """A task whose only feature is done and proven, with `pr` as its PR link and `readme` as README.md."""
    at_build(task)
    write(task, ".specs/features/F1.1-template/feature.yaml",
          (FEATURE + "roadmap: F1.1\nrepo: skills\n" + ("pr: %s\n" % pr if pr else "")).format(status="done"))
    write(task, ".specs/roadmap.yaml", ROAD.format(m="done", f="done"))
    write(task, "validations/V-01-published.yaml", V01.replace("status: pending", "status: passed"))
    if readme is not None:
        write(task, "README.md", readme)


def test_step_merge_waits_on_open_pr(task):
    two = README_WT.format(wt="repos/skills").replace(
        "---\n\n#", "  - name: iac\n    origin: ~/projects/iac\n    worktree: repos/iac\n    branch: feat/x\n---\n\n#")
    at_pr(task, pr="https://example.org/pr/1", readme=two)
    st = full_step(task)
    assert (st["step"], st["reason"]) == ("merge", "every feature has a PR; not merged: skills, iac")
    assert [(b["id"], b["state"], b["waiting"]) for b in st["blockers"]] == [
        ("skills", "unmerged", True), ("iac", "unmerged", False)]
    assert turn_of(task) is True  # iac has no PR: merging it is the user's move
    write(task, "README.md", README_WT.format(wt="repos/skills"))
    assert [b["waiting"] for b in full_step(task)["blockers"]] == [True]
    assert turn_of(task) is False  # only the reviewer can move


def test_step_local_merge_stays_at_pr(task):
    at_pr(task, readme=README_WT.format(wt="repos/skills"))
    assert step_of(task) == {"step": "pr", "reason": "F1.1-template has no PR"}
    assert turn_of(task) is True


def test_step_finish_after_merged(task):
    at_pr(task, readme=merged(README_WT.format(wt="repos/skills")))  # a local merge: no PR link
    assert step_of(task) == {"step": "finish", "reason": "every repo is merged; worktrees remain: skills"}
    assert blockers_of(task) == [("skills", "repo", "worktree")]
    assert turn_of(task) is True


def test_step_close_without_worktree(task):
    at_pr(task, readme=README_WT.format(wt="null"))
    assert step_of(task) == {"step": "close", "reason": "no repo has a worktree"}
    assert full_step(task)["blockers"] == [] and turn_of(task) is True
    write(task, "README.md", merged(README_WT.format(wt="null")))
    assert step_of(task) == {"step": "close", "reason": "no repo has a worktree"}
    assert turn_of(task) is True


def test_step_abandoned_goes_to_finish_then_close(task):
    at_build(task)
    readme = README_WT.format(wt="repos/skills").replace("---\n\n#", "abandoned: 2026-11-21\nabandoned_why: x\n---\n\n#")
    write(task, "README.md", readme)
    assert step_of(task) == {"step": "finish", "reason": "abandoned; worktrees remain: skills"}
    assert blockers_of(task) == [("skills", "repo", "worktree")]
    write(task, "README.md", readme.replace("worktree: repos/skills", "worktree: null"))
    assert step_of(task) == {"step": "close", "reason": "abandoned; no repo has a worktree"}
    assert turn_of(task) is True


def test_step_skips_decisions_waiting_on_others(task):
    write(task, "decisions/D-02-name.yaml", D02)
    write(task, "acs.yaml", DECIDING)
    write(task, "pending.yaml", "- id: P-1\n  with: [team]\n  action: Pick the prefix\n  refs: [D-02]\n  status: open\n")
    assert step_of(task)["step"] == "plan"
    write(task, "pending.yaml", "- id: P-1\n  with: [team]\n  action: Pick the prefix\n  refs: [D-02]\n  status: done\n")
    assert step_of(task)["step"] == "decide"
    write(task, "decisions/D-02-name.yaml", D02.replace("status: open", "status: proposed"))
    write(task, "validations/V-02-spike.yaml", SPIKE)
    assert step_of(task)["step"] == "plan"


def waiting_of(root):
    return {b["id"]: b["waiting"] for b in full_step(root)["blockers"]}


def test_blocker_in_open_pending_refs_waits(task):
    at_build(task)
    assert waiting_of(task) == {"F1.1-template": False}
    write(task, "pending.yaml", "- id: P-1\n  with: [team]\n  action: Review it\n  refs: [F1.1-template]\n  status: open\n")
    assert waiting_of(task) == {"F1.1-template": True}
    for closed in ("done", "dropped"):
        write(task, "pending.yaml",
              "- id: P-1\n  with: [team]\n  action: Review it\n  refs: [F1.1-template]\n  status: %s\n" % closed)
        assert waiting_of(task) == {"F1.1-template": False}


def test_decision_proposed_to_others_waits(task):
    write(task, "acs.yaml", DECIDING)
    write(task, "decisions/D-02-name.yaml", D02)
    assert waiting_of(task) == {"D-02": False}
    proposed = D02.replace("status: open", "status: proposed")
    write(task, "decisions/D-02-name.yaml", proposed)
    assert waiting_of(task) == {"D-02": True}
    write(task, "decisions/D-02-name.yaml", proposed.replace("discuss_with: [team]", "discuss_with: [team, me]"))
    assert waiting_of(task) == {"D-02": False}
    write(task, "decisions/D-02-name.yaml", proposed.replace("discuss_with: [team]\n", ""))
    assert waiting_of(task) == {"D-02": False}


def pending_on(*refs):
    return "- id: P-1\n  with: [team]\n  action: Run it\n  refs: [%s]\n  status: open\n" % ", ".join(refs)


def test_item_waits_when_all_it_misses_waits(task):
    at_build(task)
    write(task, ".specs/features/F1.1-template/feature.yaml", (FEATURE + "roadmap: F1.1\nrepo: skills\n").format(status="done"))
    write(task, ".specs/roadmap.yaml", ROAD.format(m="done", f="done"))
    assert step_of(task)["step"] == "review"
    assert waiting_of(task) == {"AC-1": False}
    write(task, "pending.yaml", pending_on("V-01"))
    assert waiting_of(task) == {"AC-1": True}
    # a second validation the user still runs keeps the item the user's
    write(task, "acs.yaml", ACS.replace("validations: [V-01]", "validations: [V-01, V-03]"))
    write(task, "validations/V-03-other.yaml", V01.replace("id: V-01", "id: V-03"))
    assert step_of(task)["step"] == "review"
    assert waiting_of(task) == {"AC-1": False}
    write(task, "pending.yaml", pending_on("V-01", "V-03"))
    assert waiting_of(task) == {"AC-1": True}
    # below built: a child decision that sits with the team in a pending item
    write(task, "acs.yaml", ACS)
    write(task, "decisions/D-02-name.yaml", D02)
    write(task, "pending.yaml", pending_on("D-02"))
    assert full_step(task)["blockers"] == [{"id": "AC-1", "kind": "item", "state": "deciding", "waiting": True}]


def turn_of(root):
    """your_turn by the step's rules alone: the fixture's own check failures are cleared first."""
    t = loaded(root)
    t.failures = []
    return t.step()["your_turn"]


def at_done(task):
    """A task past finish: the feature done with its PR, V-01 passed, no worktree, every status written."""
    at_build(task)
    write(task, ".specs/features/F1.1-template/feature.yaml",
          (FEATURE + "roadmap: F1.1\nrepo: skills\npr: https://example.org/pr/1\n").format(status="done"))
    write(task, ".specs/roadmap.yaml", ROAD.format(m="done", f="done"))
    write(task, "validations/V-01-published.yaml", V01.replace("status: pending", "status: passed"))
    write(task, "acs.yaml", ACS.replace("status: decided", "status: concluded"))
    write(task, "README.md", README_WT.format(wt="null"))


def test_your_turn_by_step(task):
    # decide: a decision proposed to others only is not the user's; an open one is
    write(task, "acs.yaml", DECIDING)
    write(task, "decisions/D-02-name.yaml", D02.replace("status: open", "status: proposed"))
    assert step_of(task)["step"] == "decide" and turn_of(task) is False
    write(task, "decisions/D-02-name.yaml", D02)
    assert turn_of(task) is True
    # spike: a spike someone else runs is not the user's
    write(task, "decisions/D-02-name.yaml", D02.replace("status: open", "status: proposed"))
    write(task, "validations/V-02-spike.yaml", SPIKE)
    write(task, ".specs/roadmap.yaml", ROADMAP)
    assert step_of(task)["step"] == "spike" and turn_of(task) is True
    write(task, "pending.yaml", pending_on("V-02"))
    assert turn_of(task) is False
    # build: always the user's, even with the feature in a pending item
    write(task, "pending.yaml", "[]\n")
    write(task, "decisions/D-02-name.yaml", D02.replace("status: open", "status: dropped"))
    write(task, "validations/V-02-spike.yaml", SPIKE.replace("status: pending", "status: dropped"))
    write(task, "acs.yaml", ACS)
    at_build(task)
    write(task, "pending.yaml", pending_on("F1.1-template"))
    assert step_of(task)["step"] == "build" and full_step(task)["blockers"][0]["waiting"] is True
    assert turn_of(task) is True
    # review: the validation with the team is not the user's
    write(task, ".specs/features/F1.1-template/feature.yaml", (FEATURE + "roadmap: F1.1\nrepo: skills\n").format(status="done"))
    write(task, ".specs/roadmap.yaml", ROAD.format(m="done", f="done"))
    write(task, "pending.yaml", pending_on("V-01"))
    assert step_of(task)["step"] == "review" and turn_of(task) is False
    write(task, "pending.yaml", "[]\n")
    assert turn_of(task) is True


def test_an_open_follow_up_holds_nothing(task):
    refs = FOLLOW_UP.replace("[D-01]", "[D-02, AC-1.1, AC-1, V-01, F1.1-template]")

    def seen():
        out = [full_step(task)]
        for gate in (("plan",), ("pr",), ("spec", "F1.1-template")):
            t = loaded(task)
            t.gate(*gate)
            out.append((t.warnings, t.failures))
        return out

    def same_with_a_follow_up():
        (task / "follow-ups.yaml").unlink(missing_ok=True)
        before = seen()
        write(task, "follow-ups.yaml", refs)
        assert seen() == before
        return before[0]["step"]

    write(task, "decisions/D-02-name.yaml", D02)
    write(task, "acs.yaml", DECIDING)
    assert same_with_a_follow_up() == "decide"
    write(task, "decisions/D-02-name.yaml", D02.replace("status: open", "status: dropped"))
    write(task, "acs.yaml", ACS)
    at_build(task)
    assert same_with_a_follow_up() == "build"
    at_done(task)
    assert same_with_a_follow_up() == "close"


def test_failure_makes_it_your_turn(task):
    at_done(task)
    write(task, "README.md", README_WT.format(wt="repos/skills"))  # merge, waiting only on the PR's reviewer
    assert step_of(task)["step"] == "merge" and turn_of(task) is False
    t = loaded(task)
    assert t.failures
    assert t.step()["your_turn"] is True


def test_item_with_nothing_to_wait_on_does_not_wait(task):
    everything = {"D-01", "D-02", "V-01"}
    write(task, "acs.yaml", ACS.replace("      validations: [V-01]\n", ""))
    t = loaded(task)
    assert [m["id"] for m in t.missing(t.items[0]["requirements"][0])] == [None]
    assert t.item_waits("AC-1", everything) is False
    write(task, "acs.yaml", "- id: AC-1\n  text: \"x\"\n  status: discovery\n  requirements: []\n")
    assert loaded(task).item_waits("AC-1", everything) is False


def test_report_first_line_is_the_step(task, capsys):
    run(task)
    assert capsys.readouterr().out.splitlines()[0] == "Step: plan - no .specs/roadmap.yaml · read steps/plan.md"
    _, data = json_of(task, capsys)
    assert data["step"] == {"step": "plan", "reason": "no .specs/roadmap.yaml", "your_turn": True,
                            "read": "steps/plan.md", "flow": None,
                            "blockers": [{"id": "roadmap.yaml", "kind": "roadmap", "state": "missing", "waiting": False}]}


def test_json_step_has_blockers_and_your_turn(task, capsys):
    at_build(task)
    run(task)
    assert capsys.readouterr().out.splitlines()[0] == (
        "Step: build - F1.1-template is building · read steps/plan.md, then /flow steps/build.md")
    _, data = json_of(task, capsys)
    assert data["step"] == {"step": "build", "reason": "F1.1-template is building", "your_turn": True,
                            "read": "steps/plan.md", "flow": "steps/build.md",
                            "blockers": [{"id": "F1.1-template", "kind": "feature", "state": "building",
                                          "waiting": False}]}

def test_step_blockers_for_an_unspecd_feature(task):
    write(task, ".specs/roadmap.yaml", ROAD.format(m="planned", f="planned"))
    assert step_of(task) == {"step": "build", "reason": "F1.1 is planned"}
    assert blockers_of(task) == [("F1.1", "feature", "planned")]


# ------------------------------------------------------------ sources digest

CONTEXT = "---\ncode: NOW\nread_on: 2026-11-12\n---\n\n## NOW-1 Today\n\nThe build makes it.\n"


def digest_task(task):
    write(task, "context/now.md", CONTEXT)
    return task


def replace_once(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)


def test_digest_has_one_short_hash_per_group(task):
    digest = status.sources_digest(str(digest_task(task)))
    assert list(digest) == ["context", "acs", "decisions"]
    assert all(len(h) == 12 and int(h, 16) >= 0 for h in digest.values())
    assert status.sources_digest(str(task)) == digest


def test_digest_ignores_what_the_scripts_write(task):
    digest_task(task)
    base = status.sources_digest(str(task))
    write(task, "acs.yaml", ACS.replace("status: decided", "status: concluded"))
    write(task, "decisions/D-01-source.yaml", replace_once(D01, "date: 2026-11-12", "date: 2026-11-20"))
    write(task, "context/now.md", replace_once(CONTEXT, "read_on: 2026-11-12", "read_on: 2026-11-20"))
    write(task, "context/archive/old.md", "frozen\n")
    assert status.sources_digest(str(task)) == base


def test_digest_follows_hand_edits_in_their_own_group_only(task):
    digest_task(task)
    base = status.sources_digest(str(task))
    original = {"context/now.md": CONTEXT, "acs.yaml": ACS, "decisions/D-01-source.yaml": D01}
    edits = [
        ("context/now.md", replace_once(CONTEXT, "The build makes it.", "A second build makes it."), ["context"]),
        ("acs.yaml", replace_once(ACS, "a separate template exists", "a template exists"), ["acs"]),
        ("acs.yaml", replace_once(ACS, "  status: decided\n  requirements", "  status: dropped\n  requirements"), ["acs"]),
        ("decisions/D-01-source.yaml", replace_once(D01, "- Simplest.", "- Cheapest."), ["decisions"]),
        ("decisions/D-01-source.yaml", replace_once(D01, "status: decided", "status: superseded"), ["decisions"]),
        ("decisions/D-01-source.yaml", replace_once(D01, "status: chosen", "status: alternative"), ["decisions"]),
    ]
    for rel, text, groups in edits:
        write(task, rel, text)
        now = status.sources_digest(str(task))
        assert [g for g in base if now[g] != base[g]] == groups, (rel, text)
        write(task, rel, original[rel])


def test_digest_is_stable_across_line_endings_and_yaml_layout(task):
    digest_task(task)
    base = status.sources_digest(str(task))
    for rel, text in [("context/now.md", CONTEXT), ("acs.yaml", ACS), ("decisions/D-01-source.yaml", D01)]:
        (task / rel).write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    assert status.sources_digest(str(task)) == base
    reordered = (
        "options:\n  - status: chosen\n    name:   \"Base build\"\n"
        "why: |\n  - Simplest.\nquestion: |\n  Which build makes it?\ndecision: |\n  The base build.\n"
        "discuss_with: [PO]\nborn_from: []\ndate: 2026-11-12\nstatus: decided\n"
        "title: \"Where the template comes from\"\nid: D-01\n"
    )
    write(task, "decisions/D-01-source.yaml", reordered)
    assert status.sources_digest(str(task)) == base
    reordered_acs = (
        "- requirements:\n"
        "    - validations:   [V-01]\n"
        "      decision: D-01\n"
        "      text:   \"a separate template exists\"\n"
        "      status: decided\n"
        "      id: AC-1.1\n"
        "  status: decided\n"
        "  text:   \"The build produces a template.\"\n"
        "  id: AC-1\n"
    )
    write(task, "acs.yaml", reordered_acs)
    assert status.sources_digest(str(task)) == base


def test_digest_of_a_task_without_context_is_the_hash_of_nothing(task):
    assert status.sources_digest(str(task))["context"] == status._short_hash({})


# ------------------------------------------------------------ the brief: one warning, no step, no failure

def brief_warnings(task):
    return [w for w in loaded(task).warnings if w.startswith("brief.md")]


def test_a_decided_task_goes_to_plan_with_or_without_a_brief(demo, capsys):
    for write_brief in (lambda: None, lambda: stamp(demo), lambda: stamp(demo, acs="not-a-hash")):
        write_brief()
        assert step_of(demo) == {"step": "plan", "reason": "no .specs/roadmap.yaml"}
        assert next_of(demo, capsys) == (0, "/task demo plan\n")


def test_the_brief_never_changes_the_step(task):
    briefs = (lambda: write(task, "brief.md", BRIEF.format(date="null")),
              lambda: write(task, "brief.md", BRIEF.format(date="2026-11-12")),
              lambda: stamp(task),
              lambda: stamp(task, context="old", acs="old", decisions="old"))

    def same_with_any_brief():
        (task / "brief.md").unlink(missing_ok=True)
        before = full_step(task)
        for write_brief in briefs:
            write_brief()
            assert full_step(task) == before
        return before["step"]

    write(task, "decisions/D-02-name.yaml", D02)
    write(task, "acs.yaml", DECIDING)
    assert same_with_any_brief() == "decide"
    write(task, "decisions/D-02-name.yaml", D02.replace("status: open", "status: dropped"))
    write(task, "acs.yaml", ACS)
    assert same_with_any_brief() == "plan"
    at_build(task)
    assert same_with_any_brief() == "build"
    at_done(task)
    assert same_with_any_brief() == "close"


def test_an_outdated_brief_gives_one_warning(task):
    write(task, "context/now.md", CONTEXT)
    assert brief_warnings(task) == []
    stamp(task)
    assert brief_warnings(task) == []
    write(task, "decisions/D-01-source.yaml", replace_once(D01, "date: 2026-11-12", "date: 2026-11-20"))
    assert brief_warnings(task) == []  # a date a script stamps is no change
    write(task, "context/now.md", replace_once(CONTEXT, "The build makes it.", "A second build makes it."))
    assert brief_warnings(task) == ["brief.md: snapshot of 2026-11-12; context changed since"]
    write(task, "acs.yaml", replace_once(ACS, "a separate template exists", "a template exists"))
    write(task, "decisions/D-01-source.yaml", replace_once(D01, "- Simplest.", "- Cheapest."))
    assert brief_warnings(task) == ["brief.md: snapshot of 2026-11-12; context, acs, decisions changed since"]
    stamp(task)
    text = (task / "brief.md").read_text(encoding="utf-8")
    write(task, "brief.md", replace_once(text, '  acs: "%s"\n' % status.sources_digest(str(task))["acs"], ""))
    assert brief_warnings(task) == ["brief.md: snapshot of 2026-11-12; acs changed since"]
    stamp(task, date="null", decisions="not-a-hash")
    assert brief_warnings(task) == ["brief.md: snapshot with no date; decisions changed since"]


@pytest.mark.parametrize("sources", ["", "sources: abc123abc123\n", "sources: {}\n"])
def test_an_unstamped_brief_warns_with_its_date(task, sources):
    for date, warning in (("2026-11-12", "brief.md: snapshot of 2026-11-12"),
                          ("null", "brief.md: snapshot with no date"),
                          ("YYYY-MM-DD", "brief.md: snapshot with no date")):
        write(task, "brief.md", BRIEF.format(date=date).replace("---\n\n#", sources + "---\n\n#"))
        assert brief_warnings(task) == [warning]


@pytest.mark.parametrize("body", [
    "\n## BRIEF-1 Today\n",
    "\n## BRIEF-2 Target\n\nBy hand.\n\n## BRIEF-4 Open items\n",
    "\n## BRIEF-2 Target\n\n<!-- task:generated requirements -->\nold\n<!-- /task:generated -->\n",
    "\n## BRIEF-2 Target\n\n<!-- task:generated requirements -->\nold\n\nBy hand.\n",
    "\nSee D-02, D-05, D-99 and AC-9.9.\n",
])
def test_nothing_in_the_brief_fails_the_checks(task, body):
    obsolete_task(task)
    assert loaded(task).failures == []
    write(task, "brief.md", BRIEF.format(date="2026-11-12") + body)
    assert loaded(task).failures == []


# ------------------------------------------------------------ obsolete ids

def superseded(ident, by, born_from="[D-01]"):
    return ("id: %s\ntitle: \"Old\"\nstatus: superseded\nborn_from: %s\nsuperseded_by: %s\n"
            "question: |\n  Which?\ndecision: |\n  Old.\n" % (ident, born_from, by))


def obsolete_task(task):
    """D-02 -> D-03 -> D-04 (active), D-05 dropped."""
    write(task, "decisions/D-02-old.yaml", superseded("D-02", "D-03"))
    write(task, "decisions/D-03-older.yaml", superseded("D-03", "D-04").replace("Old", "Older") + "supersedes: D-02\n")
    write(task, "decisions/D-04-name.yaml", D01.replace("D-01", "D-04").replace("born_from: []", "born_from: [D-01]")
          + "supersedes: D-03\n")
    write(task, "decisions/D-05-gone.yaml", D02.replace("D-02", "D-05").replace("status: open", "status: dropped"))
    return task


def open_items(body):
    return "\n## BRIEF-4 Open items\n\n<!-- task:generated open-items -->\n%s\n<!-- /task:generated -->\n" % body


def requirements(body):
    return "\n## BRIEF-2 Target\n\n<!-- task:generated requirements -->\n%s\n<!-- /task:generated -->\n" % body


def test_obsolete_ids_pass(task):
    obsolete_task(task)
    write(task, "journal.yaml", "- id: J-001\n  date: 2026-11-12\n  type: decision\n  text: D-02 and D-05 went away\n"
          "  refs: [D-02, D-03, D-05]\n")
    write(task, "context/now.md", "---\ncode: NOW\n---\n\n## NOW-1 History\n\nD-02 was superseded; D-05 dropped.\n")
    write(task, "README.md", "# x\n\nOnce D-03.\n")
    assert loaded(task).failures == []


# ------------------------------------------------------------ the open-items block of the brief

D03_SPIKED = ("id: D-03\ntitle: \"Lock\"\nstatus: proposed\nborn_from: [D-01]\ndiscuss_with: [me]\n"
              "question: |\n  Which lock?\ndecision: |\n  A file lock.\n")
V02_SPIKE = "id: V-02\ntitle: \"Lock holds\"\nstatus: pending\ndecides: [D-03]\nhow: |\n  Two clones.\n"
PENDING = ("- id: P-1\n  with: [PO, me]\n  action: Ask for the snapshot\n  status: open\n\n"
           "- id: P-2\n  with: [PO]\n  action: Old ask\n  status: done\n  closed: 2026-11-12\n")


def busy_task(task):
    write(task, "decisions/D-02-name.yaml", D02)
    write(task, "decisions/D-03-lock.yaml", D03_SPIKED)
    write(task, "validations/V-02-lock.yaml", V02_SPIKE)
    write(task, "pending.yaml", PENDING)
    return task


def test_open_items_block_groups_by_person(task):
    busy_task(task)
    assert status.open_items_block(status.Task(str(task))) == (
        "**PO**\n- P-1 (pending) Ask for the snapshot\n\n"
        "**me**\n- D-03 (proposed) Lock - awaiting spike V-02\n- P-1 (pending) Ask for the snapshot\n\n"
        "**team**\n- D-02 (open) Template name")


def test_open_items_block_when_nothing_is_open(task):
    assert status.open_items_block(status.Task(str(task))) == \
        "None: no decision is open or proposed and no pending item is open."


def test_open_items_block_lists_a_pending_item_with_nobody_named(task):
    write(task, "pending.yaml", "- id: P-1\n  with: []\n  action: Ask\n  status: open\n")
    assert status.open_items_block(status.Task(str(task))) == "**(nobody named)**\n- P-1 (pending) Ask"


ACS_TWO = ACS + """\
- id: X-1
  text: "Something beyond   the base text"
  status: decided
  requirements:
    - id: X-1.1
      text: "kept"
      status: decided
      decision: D-01
      validations: [V-01]
    - id: X-1.2
      text: "gone"
      status: dropped
      decision: D-01
      validations: [V-01]
- id: X-2
  text: "Dropped item"
  status: dropped
  requirements:
    - id: X-2.1
      text: "gone with its item"
      status: dropped
      decision: D-01
      validations: [V-01]
"""


def test_requirements_block_lists_items_in_acs_order(task):
    write(task, "acs.yaml", ACS_TWO)
    assert status.requirements_block(status.Task(str(task))) == (
        "- **AC-1** The build produces a template.\n"
        "  - AC-1.1 (D-01) a separate template exists\n"
        "- **X-1** Something beyond the base text\n"
        "  - X-1.1 (D-01) kept")


def root_line(task, decision):
    write(task, "acs.yaml", ACS.replace("decision: D-01", decision))
    return status.requirements_block(status.Task(str(task))).split("\n")[1]


def test_requirements_block_names_the_active_root(task):
    obsolete_task(task)
    assert root_line(task, "decision: D-02") == "  - AC-1.1 (D-04) a separate template exists"
    assert root_line(task, "decision: D-05") == "  - AC-1.1 (no active root) a separate template exists"
    write(task, "decisions/D-06-gone.yaml", superseded("D-06", "D-05"))
    assert root_line(task, "decision: D-06") == "  - AC-1.1 (no active root) a separate template exists"
    assert root_line(task, "validations: [V-01]") == "  - AC-1.1 (no active root) a separate template exists"


def test_requirements_block_when_acs_is_empty(task):
    write(task, "acs.yaml", "[]\n")
    assert status.requirements_block(status.Task(str(task))) == "None: acs.yaml has no requirements."
    write(task, "acs.yaml", "- id: X-2" + ACS_TWO.split("- id: X-2")[1])
    assert status.requirements_block(status.Task(str(task))) == "None: acs.yaml has no requirements."


def test_requirements_block_with_a_list_as_decision(task):
    assert root_line(task, "decision: [D-01]") == "  - AC-1.1 (no active root) a separate template exists"


@pytest.mark.parametrize("rel,text,expected", [
    ("decisions/D-02-name.yaml", D02.replace("born_from: [D-01]", "born_from: D-01"),
     "D-02: born_from must be a list ([D-01])"),
    ("decisions/D-02-name.yaml", D02.replace("discuss_with: [team]", "discuss_with: team"),
     "D-02: discuss_with must be a list ([team])"),
    ("validations/V-01-published.yaml", V01 + "decides: D-01\n", "V-01: decides must be a list ([D-01])"),
    ("acs.yaml", ACS.replace("validations: [V-01]", "validations: V-01"),
     "acs.yaml: AC-1.1 validations must be a list ([V-01])"),
    ("pending.yaml", "- id: P-1\n  with: me\n  action: Ask\n  status: pending\n",
     "pending.yaml: P-1 with must be a list ([me])"),
    ("journal.yaml", "- id: J-001\n  date: 2026-11-12\n  type: decision\n  text: x\n  refs: D-01\n",
     "journal.yaml: J-001 refs must be a list ([D-01])"),
    (".specs/features/F1.1-template/feature.yaml", FEATURE.format(status="building").replace("[D-01]", "D-01"),
     "F1.1-template: story.decisions must be a list ([D-01])"),
])
def test_a_single_value_list_field_fails(task, rel, text, expected, capsys):
    write(task, rel, text)
    assert run(task) == 1
    assert expected in loaded(task).failures, loaded(task).failures


def test_absent_or_null_list_field_and_single_id_fields_pass(task):
    write(task, "decisions/D-01-source.yaml", D01.replace("born_from: []", "born_from:").replace("discuss_with: [PO]\n", ""))
    write(task, "decisions/D-02-name.yaml",
          D02.replace("status: open", "status: superseded\ndecision: x\nsuperseded_by: D-01"))
    t = loaded(task)
    assert not [f for f in t.failures if "must be a list" in f], t.failures
    assert t.req_status({"id": "AC-1.1", "decision": "D-01", "validations": ["V-01"]}) == "decided"


# ---------------------------------------------------------------- next session

ROAD_NEXT = """\
vision: x
milestones:
  - id: M1
    title: M
    status: {m1}
    outcome: o
    features:
      - id: F1.1
        title: First
        status: {f11}
        goal: g
        done_when: d
        blocked_by: []
      - id: F1.2
        title: Second
        status: {f12}
        goal: g
        done_when: d
        blocked_by: [F1.1]
  - id: M2
    title: N
    status: {m2}
    outcome: o
    features:
      - id: F2.1
        title: Third
        status: {f21}
        goal: g
        done_when: d
        blocked_by: [M1]
"""


@pytest.fixture
def demo(tmp_path):
    """A stamped task folder named like a real one, its slug `demo`."""
    root = tmp_path / "skills" / "2026-12-08-1000-demo"
    write(root, "acs.yaml", ACS)
    write(root, "decisions/D-01-source.yaml", D01)
    write(root, "validations/V-01-published.yaml", V01)
    write(root, "journal.yaml", "[]\n")
    write(root, "pending.yaml", "[]\n")
    return root


ROAD_M3 = """\
  - id: M3
    title: O
    status: {m3}
    outcome: o
    features:
      - id: F3.1
        title: Fourth
        status: {f31}
        goal: g
        done_when: d
        blocked_by: [M2]
"""


def plan_features(root, f11="planned", f12="planned", f21="planned", stale=False, f31=None, mergeable=(),
                  prs=(), repo=None, **unlinked):
    """The roadmap with each feature's status, a feature.yaml for each one not planned, and the unlinked ones.
    `f31` adds a third milestone, `mergeable` the milestones with a mergeable_alone, `prs` the roadmap ids
    whose feature has a PR, `repo` the repo every feature names."""
    for rid, st in (("F1.1", f11), ("F1.2", f12), ("F2.1", f21), ("F3.1", f31)):
        if st not in (None, "planned"):
            write(root, ".specs/features/%s-x/feature.yaml" % rid,
                  "id: %s-x\ntitle: t\nsize: M\nstatus: %s\nroadmap: %s\n" % (rid, st, rid)
                  + ("repo: %s\n" % repo if repo else "") + ("pr: https://example.org/pr/%s\n" % rid if rid in prs else ""))
    for name, st in unlinked.items():
        write(root, ".specs/features/%s/feature.yaml" % name, "id: %s\ntitle: t\nsize: S\nstatus: %s\n" % (name, st))
    m1 = status.flow_roadmap.milestone_status([f11, f12])
    road = ROAD_NEXT.format(
        m1=m1, f11="planned" if stale else f11, f12=f12, m2=status.flow_roadmap.milestone_status([f21]), f21=f21)
    if f31 is not None:
        road += ROAD_M3.format(m3=status.flow_roadmap.milestone_status([f31]), f31=f31)
    for mid in mergeable:
        road = road.replace("  - id: %s\n" % mid, "  - id: %s\n    mergeable_alone: \"additive\"\n" % mid)
    write(root, ".specs/roadmap.yaml", road)


def next_of(root, capsys):
    code = run(root, "--next")
    return code, capsys.readouterr().out


@pytest.mark.parametrize("statuses,unlinked,expected", [
    ({"f11": "done", "f21": "building"}, {}, "/task demo F2.1"),
    ({"f11": "done"}, {"F1.1-branch-review": "approved"}, "/task demo F1.1-branch-review"),
    ({"f11": "done", "f21": "draft"}, {"F1.1-branch-review": "approved"}, "/task demo F2.1"),
])
def test_next_names_the_started_feature_first(demo, capsys, statuses, unlinked, expected):
    plan_features(demo, **statuses, **unlinked)
    assert next_of(demo, capsys) == (0, expected + "\n")


def test_next_names_the_first_ready_feature(demo, capsys):
    plan_features(demo, f11="done")
    assert next_of(demo, capsys) == (0, "/task demo F1.2\n")
    status.flow_roadmap.cmd_roadmap(str(demo / ".specs"))
    assert "Ready to start: F1.2 Second\n" in capsys.readouterr().out
    plan_features(demo, f11="done", f12="done")
    assert next_of(demo, capsys) == (0, "/task demo F2.1\n")


PR_FEATURE = "id: final-pr\ntitle: Final PR\nsize: S\nstatus: {status}\nkind: pr\n"
PR_NOTE = '  pr_note: |\n    Proven in the E2E.\n  text: "The build'


def test_open_pr_feature_holds_no_step_and_no_next(demo, capsys):
    plan_features(demo, f11="done", f12="done", f21="done")
    write(demo, ".specs/features/final-pr/feature.yaml", PR_FEATURE.format(status="approved"))
    assert next_of(demo, capsys) == (0, "/task demo review\n")
    write(demo, "acs.yaml", ACS.replace('  text: "The build', PR_NOTE))
    step = loaded(demo).step()
    assert step["step"] == "pr" and "final-pr" not in [b["id"] for b in step["blockers"]]
    assert step["blockers"]


SETTLED = ("findings:\n  - id: R-1\n    text: t\n    source: independent-review\n    action: fix\n    task: T1\n"
           "  - id: R-2\n    text: t\n    source: independent-review\n    action: wontfix\n    reason: r\n")
FIX_TASK = "tasks:\n  - id: T1\n    title: t\n    covers: [AC1]\n    status: {status}\n"


def at_pr_step(root, readme=None):
    """Every feature done in repo skills and every item with a pr_note, so the Step is pr."""
    plan_features(root, f11="done", f12="done", f21="done", repo="skills")
    write(root, "acs.yaml", ACS.replace('  text: "The build', PR_NOTE))
    if readme:
        write(root, "README.md", readme)


def add_pr_feature(root, name="final-pr", status="review", extra="", review=None):
    write(root, ".specs/features/%s/feature.yaml" % name,
          "id: %s\ntitle: t\nsize: S\nstatus: %s\nkind: pr\nrepo: skills\n%s" % (name, status, extra))
    if review is not None:
        write(root, ".specs/features/%s/review.yaml" % name, review)


def gate_pr(root, capsys):
    capsys.readouterr()
    code = run(root, "--gate", "pr")
    return code, capsys.readouterr().out


def test_gate_pr_needs_a_pr_feature(demo, capsys):
    at_pr_step(demo)
    missing = "gate pr: skills has no PR feature: create it with flow.py new <name> --pr-feature"
    code, out = gate_pr(demo, capsys)
    assert code == 1 and missing in out
    add_pr_feature(demo, "m1-pr", status="done", review="findings: []\naxes: [independent]\n")
    add_pr_feature(demo, "m2-pr", extra="pr: https://example.org/pr/2\n", review="findings: []\naxes: [independent]\n")
    code, out = gate_pr(demo, capsys)
    assert code == 1 and missing in out


def test_gate_pr_refuses_several_open_pr_features(demo, capsys):
    at_pr_step(demo)
    add_pr_feature(demo, "final-pr", review="findings: []\naxes: [independent]\n")
    add_pr_feature(demo, "other-pr", review="findings: []\naxes: [independent]\n")
    code, out = gate_pr(demo, capsys)
    assert code == 1 and "gate pr: skills has several open PR features: final-pr, other-pr" in out


@pytest.mark.parametrize("review", [None, "findings: []\naxes: [spec, standards]\n",
                                    "findings:\n  - id: R-1\n    text: t\n    source: spec-review\n    action: wontfix\n"
                                    "    reason: r\n"])
def test_gate_pr_needs_the_independent_review(demo, capsys, review):
    at_pr_step(demo)
    add_pr_feature(demo, review=review)
    code, out = gate_pr(demo, capsys)
    assert code == 1 and "gate pr: final-pr has no independent review" in out


def test_gate_pr_names_open_findings_and_tasks(demo, capsys):
    at_pr_step(demo)
    review = SETTLED.replace("    action: wontfix\n    reason: r\n", "")
    add_pr_feature(demo, extra=FIX_TASK.format(status="verifying"), review=review)
    code, out = gate_pr(demo, capsys)
    assert code == 1
    assert "gate pr: final-pr finding R-2 has no outcome" in out and "gate pr: final-pr task T1 is verifying" in out
    assert "R-1" not in out and "no independent review" not in out


@pytest.mark.parametrize("local", [False, True])
def test_gate_pr_passes_a_settled_round_on_a_pr_and_a_local_merge(demo, capsys, local):
    at_pr_step(demo, LOCAL if local else None)
    assert loaded(demo).step()["step"] == "pr"
    add_pr_feature(demo, extra=FIX_TASK.format(status="done"), review=SETTLED)
    code, out = gate_pr(demo, capsys)
    assert code == 0, out
    assert "gate pr" not in out


def test_next_names_the_step_when_not_building(demo, capsys):
    assert next_of(demo, capsys) == (0, "/task demo plan\n")
    plan_features(demo, f11="done", f12="done", f21="done")
    assert next_of(demo, capsys) == (0, "/task demo review\n")


@pytest.mark.parametrize("f11,expected", [("planned", "/task demo F1.1"), ("done", "/task demo F1.2")])
def test_next_reads_a_roadmap_with_a_milestone_still_without_id(demo, capsys, f11, expected):
    plan_features(demo, f11=f11)
    road = demo / ".specs" / "roadmap.yaml"
    road.write_text(road.read_text(encoding="utf-8").replace("  - id: M2\n", "  -\n"), encoding="utf-8")
    assert next_of(demo, capsys) == (0, expected + "\n")


def test_next_prints_failures_and_no_command(demo, capsys):
    plan_features(demo, f11="building", stale=True)
    code, out = next_of(demo, capsys)
    assert code == 1
    assert out.startswith("# Failures\n") and "F1.1: roadmap status is planned but" in out
    assert "/task" not in out


# ---------------------------------------------------------------- milestone PR

LOCAL = "---\nid: demo\nrepos:\n  - name: skills\n    branch: feat/demo\n    worktree: repos/skills\n    merge: local\n---\n\n# demo\n"


@pytest.mark.parametrize("f21", ["planned", "building"])
def test_step_pr_when_a_mergeable_milestone_ends(demo, f21):
    plan_features(demo, f11="done", f12="done", f21=f21, mergeable=("M1",))
    assert step_of(demo) == {"step": "pr", "reason": "M1 is done and has no PR: F1.1-x, F1.2-x"}
    assert blockers_of(demo) == [("F1.1-x", "feature", "no-pr"), ("F1.2-x", "feature", "no-pr")]
    plan_features(demo, f11="done", f12="done", f21=f21, mergeable=("M1",), prs=("F1.1", "F1.2"))
    assert step_of(demo)["step"] == "build"


def test_step_a_milestone_without_mergeable_alone_rides_with_the_next(demo):
    plan_features(demo, f11="done", f12="done", f31="planned")
    assert step_of(demo)["step"] == "build"
    plan_features(demo, f11="done", f12="done", f21="done", f31="planned", mergeable=("M2",))
    assert step_of(demo) == {"step": "pr", "reason": "M2 is done and has no PR: F1.1-x, F1.2-x, F2.1-x"}


def test_step_skips_the_milestone_pr_of_a_local_merge_repo(demo):
    write(demo, "README.md", LOCAL)
    plan_features(demo, f11="done", f12="done", mergeable=("M1",), repo="skills")
    assert step_of(demo)["step"] == "build"
    write(demo, "README.md", LOCAL.replace("    merge: local\n", ""))
    plan_features(demo, f11="done", f12="done", mergeable=("M1",), repo="skills")
    assert step_of(demo)["step"] == "pr"


@pytest.mark.parametrize("readme, step", [(LOCAL, "merge"), (LOCAL.replace("    merge: local\n", ""), "pr")])
def test_step_resumes_a_local_merge_whose_pr_feature_is_done_at_merge(demo, readme, step):
    at_pr_step(demo, readme)
    add_pr_feature(demo, "merge", status="done", review=SETTLED)
    assert step_of(demo)["step"] == step


def test_step_final_pr_lists_only_features_without_a_pr(demo):
    plan_features(demo, f11="done", f12="done", f21="done", mergeable=("M1",), prs=("F1.1", "F1.2"))
    assert step_of(demo)["step"] == "review"
    write(demo, "acs.yaml", ACS.replace('  text: "The build produces a template."\n',
                                        '  text: "The build produces a template."\n  pr_note: "later"\n'))
    plan_features(demo, f11="done", f12="done", f21="done", mergeable=("M1",), prs=("F1.1", "F1.2"))
    assert step_of(demo) == {"step": "pr", "reason": "F2.1-x has no PR"}


def test_next_names_pr_at_a_milestone_pr(demo, capsys):
    plan_features(demo, f11="done", f12="done", mergeable=("M1",))
    assert next_of(demo, capsys) == (0, "/task demo pr\n")
