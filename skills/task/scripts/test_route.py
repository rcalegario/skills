"""Tests for the Route status.py --text prints. Run: python -m pytest <skill-dir>/scripts -q"""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import status  # noqa: E402

STEP = "read steps/plan.md, then /flow steps/build.md"


def run(capsys, task, *argv):
    capsys.readouterr()
    code = status.main([str(task), *argv])
    return code, capsys.readouterr().out.splitlines()


def route_of(capsys, task, text):
    _, out = run(capsys, task, "--text", text)
    return next(line for line in out if line.startswith("Route: "))


def test_text_prints_route_line_and_json(task, capsys):
    _, out = run(capsys, task, "--text", "continuar")
    assert out[0].startswith("Step: build - ")
    assert out[1] == "Route: continue - continue words · " + STEP
    _, out = run(capsys, task, "--json", "--text", "continuar")
    assert json.loads("\n".join(out))["route"] == {"route": "continue", "why": "continue words", "read": "steps/plan.md"}


def test_no_text_prints_no_route(task, capsys):
    _, out = run(capsys, task)
    assert not any(line.startswith("Route: ") for line in out)
    _, out = run(capsys, task, "--json")
    assert "route" not in json.loads("\n".join(out))


@pytest.mark.parametrize("text, line", [
    ("review", "Route: step review - named · read steps/review.md"),
    ("Plan o roadmap", "Route: step plan - named · read steps/plan.md"),
    ("build F1.1", "Route: step build - named · read steps/plan.md, then /flow steps/build.md"),
    ("abandon", "Route: step abandon - named · read steps/finish.md"),
    ("feedback", "Route: step feedback - named · read steps/feedback.md"),
    ("Feedback do PR 42", "Route: step feedback - named · read steps/feedback.md"),
    ("status", "Route: step status - named · follow the Step line"),
])
def test_command_word_routes_to_its_step(task, capsys, text, line):
    assert route_of(capsys, task, text) == line


def test_consolidate_still_opens_its_step(task, capsys):
    for at_a_brief in (True, False):
        assert route_of(capsys, task, "consolidate --publish") == "Route: step consolidate - named · read steps/consolidate.md"
        if at_a_brief:
            (task / "brief.md").unlink()


def test_command_word_counts_only_first(task, capsys):
    assert route_of(capsys, task, "depois a gente faz o plan").startswith("Route: none")


@pytest.mark.parametrize("text, why", [
    ("", "no text"),
    ("onde paramos", "continue words"),
    ("pode seguir", "continue words"),
    ("what's left", "continue words"),
])
def test_continue_words_and_empty_text_continue(task, capsys, text, why):
    assert route_of(capsys, task, text) == "Route: continue - %s · %s" % (why, STEP)


def test_no_signal_routes_to_none(task, capsys):
    line = route_of(capsys, task, "o deploy terminou ontem")
    assert line == "Route: none - no signal · route by the SKILL.md table"


def test_text_writes_nothing_and_keeps_exit_code(task, capsys):
    before = {p: p.read_bytes() for p in task.rglob("*") if p.is_file()}
    code, _ = run(capsys, task)
    for text in ("", "review", "continuar", "nada a ver"):
        assert run(capsys, task, "--text", text)[0] == code
    assert {p: p.read_bytes() for p in task.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("text, focus", [
    ("olha o d-02", "Focus: decision D-02"),
    ("p1 e depois F1.1", "Focus: pending P-1"),
    ("ac1.1 ficou estranho", "Focus: requirement AC-1.1"),
    ("M1", "Focus: milestone M1"),
])
def test_known_id_sets_focus(task, capsys, text, focus):
    _, out = run(capsys, task, "--text", text)
    assert out[1].startswith("Task: ") and out[2] == focus and out[3].startswith("Route: ")


@pytest.mark.parametrize("text, route", [
    ("FU-1", "Route: item FU-1 - "),
    ("fu1 ainda vale?", "Route: question - "),
])
def test_follow_up_id_sets_the_focus(task, capsys, text, route):
    follow_up = "- id: FU-1\n  text: Split it\n  refs: []\n  status: open\n  closed: null\n"
    (task / "follow-ups.yaml").write_text(follow_up, encoding="utf-8")
    _, out = run(capsys, task, "--text", text)
    assert out[2] == "Focus: follow-up FU-1" and out[3].startswith(route)


def test_target_focus_wins_over_text(task, capsys):
    _, out = run(capsys, task / "decisions" / "D-01-source.yaml", "--text", "D-02")
    assert "Focus: decision D-01" in out and "Focus: decision D-02" not in out


def test_unknown_id_sets_nothing(task, capsys):
    _, out = run(capsys, task, "--text", "D-09 e P-7")
    assert not any(line.startswith(("Focus:", "Task:")) for line in out)
    assert route_of(capsys, task, "D-09 e P-7").startswith("Route: none - ")


def test_known_id_without_cue_routes_to_item(task, capsys):
    assert route_of(capsys, task, "D-01") == "Route: item D-01 - no word cue · " + STEP
    assert route_of(capsys, task, "d-09 d-02") == "Route: item D-02 - no word cue · " + STEP
    assert route_of(capsys, task, "D-02 continua").startswith("Route: continue - ")


@pytest.mark.parametrize("text", [
    "veja os comentários do PR 7063",
    "o copilot comentou, resolve",
    "CI falhou",
    "tem conflito com a nova base",
    "o review do PR #42 tem perguntas?",
])
def test_feedback_words_route_to_feedback(task, capsys, text):
    assert route_of(capsys, task, text) == "Route: feedback - PR feedback words · read steps/feedback.md"


@pytest.mark.parametrize("text, route", [
    ("V-01 falhou na VM", "Route: item V-01 - "),
    ("check D-01", "Route: item D-01 - "),
    ("please review D-02", "Route: item D-02 - "),
    ("com base no D-01, segue", "Route: continue - "),
])
def test_generic_words_without_a_pr_are_no_feedback(task, capsys, text, route):
    assert route_of(capsys, task, text).startswith(route)


@pytest.mark.parametrize("text", ["review comments on PR 42", "pr #42 tem comentários do copilot"])
def test_feedback_with_a_pr_beats_a_command_word(task, capsys, text):
    assert route_of(capsys, task, text) == "Route: feedback - PR feedback words · read steps/feedback.md"


def test_command_word_with_a_pr_alone_stays_a_step(task, capsys):
    assert route_of(capsys, task, "review PR 42").startswith("Route: step review - ")


@pytest.mark.parametrize("text, focus", [
    ("por que o D-01 escolheu isso?", "Focus: decision D-01"),
    ("me explica o D-02", "Focus: decision D-02"),
    ("o review falhou por quê?", None),
    ("how does the brief get its date", None),
])
def test_question_routes_to_question_with_focus(task, capsys, text, focus):
    _, out = run(capsys, task, "--text", text)
    assert "Route: question - question cue · answer by the SKILL.md table" in out
    assert focus is None or focus in out


def test_yes_no_words_are_no_question_cue(task, capsys):
    assert route_of(capsys, task, "can you push the branch").startswith("Route: none - ")
    assert route_of(capsys, task, "do the deploy now").startswith("Route: none - ")


def test_continue_words_beat_the_question_mark(task, capsys):
    assert route_of(capsys, task, "onde paramos?").startswith("Route: continue - ")
