"""Tests for the text report (report.py). Run: python -m pytest <skill-dir>/scripts -q"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import status  # noqa: E402

STATE = {
    "step": {"step": "decide", "reason": "D-02 is open", "read": "steps/decide.md", "flow": None,
             "blockers": [], "your_turn": True},
    "items": [
        {"id": "AC-1", "text": "t", "status": "deciding", "pr_note": None, "requirements": ["AC-1.1", "AC-1.2"]},
        {"id": "AC-2", "text": "gone", "status": "dropped", "pr_note": None, "requirements": ["AC-2.1"]},
    ],
    "requirements": [
        {"id": "AC-1.1", "item": "AC-1", "text": "r", "status": "deciding", "decision": "D-01",
         "tree": ["D-01", "D-02"], "validations": [{"id": "V-01", "status": "passed"}],
         "missing": [{"text": "D-02 is open"}]},
        {"id": "AC-1.2", "item": "AC-1", "text": "s", "status": "decided", "decision": "D-03",
         "tree": ["D-03", "D-04"], "validations": [{"id": "V-09", "status": None}], "missing": []},
    ],
    "features": [{"id": "F1.1-a", "status": "building", "decisions": ["D-01"], "validations": []}],
    "spikes": [{"id": "V-05", "status": "pending", "where": None, "decides": ["D-02"], "blocks": []}],
    "agenda": {"me": [{"kind": "decision", "id": "D-02", "status": "open", "title": "Name  it", "awaits": ["V-05"]}]},
    "follow_ups": [],
}
STATUSES = {"D-01": "decided", "D-02": "open", "D-03": "decided", "D-04": "decided", "V-01": "passed"}
ROOTS = [["D-01"], ["D-03", "D-04"]]


def test_report_renders_from_collected_state():
    # Plain data only: no task folder and no Task exist, so every cell comes from these three inputs.
    lines = status.task_report.render(STATE, STATUSES, ROOTS, full=True).split("\n")
    assert lines[0] == "Step: decide - D-02 is open · read steps/decide.md"
    assert "| AC-1 | deciding | 2 | 3/4 | 1/2 |" in lines
    assert not any(line.startswith("| AC-2") for line in lines)
    assert "| AC-1.1 | deciding | D-01 | D-02 | D-02 (open) | V-01 (passed) | D-02 is open |" in lines
    assert "| AC-1.2 | decided | D-03, D-04 | - | - | V-09 (?) | - |" in lines
    assert "| F1.1-a | building | D-01 | - |" in lines
    assert "| V-05 | pending | - | D-02 | - |" in lines
    assert "- D-02 (open) Name it - awaiting spike V-05" in lines


def test_task_report_is_the_render_of_its_collected_state(task):
    t = status.Task(str(task))
    t.check()
    statuses = {d: dec.get("status") for d, dec in t.decisions.items()}
    statuses.update({v: val.get("status", "?") for v, val in t.validations.items()})
    assert t.report() == status.task_report.render(t.collect(), statuses, [["D-01"]])


def test_compact_report_lists_only_open_rows():
    lines = status.task_report.render(STATE, STATUSES, ROOTS).split("\n")
    assert lines[:7] == [
        "Step: decide - D-02 is open · read steps/decide.md",
        "",
        "Items 0/1 concluded · Requirements 0/2 concluded · Features 0/1 done",
        "# Open",
        "- AC-1.1 (deciding): D-02 is open",
        "- AC-1.2 (decided)",
        "- F1.1-a (building)",
    ]
    assert not any(line.startswith("| AC-") or line.startswith("| F1.1") for line in lines)
    assert "| V-05 | pending | - | D-02 | - |" in lines
    assert lines[-3:] == ["# Agenda", "**me**", "- D-02 (open) Name it - awaiting spike V-05"]


def test_compact_report_groups_requirements_sharing_status_and_missing():
    reqs = [dict(STATE["requirements"][0], id="AC-1.%d" % n, status="decided", missing=[{"text": "F1 is review"}])
            for n in (1, 2)]
    state = dict(STATE, requirements=reqs, features=[], spikes=[], agenda={})
    lines = status.task_report.render(state, STATUSES, ROOTS).split("\n")
    assert lines[2:] == ["Items 0/1 concluded · Requirements 0/2 concluded", "# Open",
                         "- AC-1.1, AC-1.2 (decided): F1 is review"]


def test_compact_report_collapses_concluded_sections():
    state = {
        "step": {"step": "close", "reason": "no repo has a worktree", "read": "steps/close.md", "flow": None,
                 "blockers": [], "your_turn": True},
        "items": [dict(STATE["items"][0], status="concluded", requirements=["AC-1.1"]), STATE["items"][1]],
        "requirements": [dict(STATE["requirements"][0], status="concluded", missing=[])],
        "features": [dict(STATE["features"][0], status="done")],
        "spikes": [],
        "agenda": {},
        "follow_ups": [],
    }
    lines = status.task_report.render(state, STATUSES, [["D-01"]]).split("\n")
    assert lines == ["Step: close - no repo has a worktree · read steps/close.md", "",
                     "Items 1/1 concluded · Requirements 1/1 concluded · Features 1/1 done"]


def test_compact_agenda_cuts_long_titles_and_brief_keeps_them():
    long = "word " * 30
    agenda = {"me": [{"kind": "pending", "id": "P-1", "status": "open", "title": long, "awaits": []}]}
    lines = status.task_report.render(dict(STATE, agenda=agenda), STATUSES, ROOTS).split("\n")
    assert lines[-1] == "- P-1 (pending) " + long.strip()[:80] + "…"
    full = status.task_report.render(dict(STATE, agenda=agenda), STATUSES, ROOTS, full=True)
    assert "- P-1 (pending) " + long.strip() in full
    assert status.task_report.agenda_lines(agenda) == {"me": ["P-1 (pending) " + long.strip()]}


def test_build_step_names_the_flow_file():
    build = {"step": "build", "reason": "F1 is building", "read": "steps/plan.md", "flow": "steps/build.md",
             "blockers": [], "your_turn": True}
    for full in (False, True):
        lines = status.task_report.render(dict(STATE, step=build), STATUSES, ROOTS, full=full).split("\n")
        assert lines[0] == "Step: build - F1 is building · read steps/plan.md, then /flow steps/build.md"
