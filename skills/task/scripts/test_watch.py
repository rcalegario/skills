"""watch.py polls a task's open PRs and prints one line per change."""
import os
import re

import pytest

import watch  # noqa: E402
from test_task import PR, merge_folder, repo_entry  # noqa: E402
from lib import fakegh  # noqa: E402  (on sys.path through watch.py)

SKILL_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..")


def polls(monkeypatch, gh, states):
    """Give the fake gh each poll's answers in turn: states[0] before the first poll, states[n] after the nth sleep."""
    queue = list(states)
    queue.pop(0)(gh)
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        queue.pop(0)(gh)
    monkeypatch.setattr(watch, "SLEEP", sleep)
    return slept


def activity(url=PR % 1, **fields):
    return lambda gh: gh.activity(url, **fields)


def merged(url=PR % 1):
    return activity(url, state="MERGED")


def lines(capsys):
    return capsys.readouterr().out.splitlines()


def test_watch_prints_a_new_comment_once(monkeypatch, capsys):
    gh = fakegh.install(monkeypatch)
    old = [("IC_1", "rev")]
    polls(monkeypatch, gh, [
        activity(comments=old),
        activity(comments=old + [("IC_2", "rev"), ("IC_3", "owner")]),
        activity(comments=old + [("IC_2", "rev"), ("IC_3", "owner")], reviews=[("PRR_4", "bot")]),
        merged()])
    assert watch.main([".", "--pr", PR % 1, "--interval", "1"]) == 0
    assert lines(capsys) == ["%s: new comment by rev" % (PR % 1), "%s: new review by bot" % (PR % 1),
                             "%s: merged" % (PR % 1)]


def test_watch_prints_a_failing_check_and_a_moved_base(monkeypatch, capsys):
    gh = fakegh.install(monkeypatch)
    slept = polls(monkeypatch, gh, [
        activity(checks=[("lint", "FAILURE")]),
        activity(checks=[("lint", "FAILURE"), ("unit", "FAILURE")], merge_state="BEHIND"),
        activity(checks=[("lint", "FAILURE"), ("unit", "FAILURE")], merge_state="BEHIND"),
        activity(checks=[("lint", "SUCCESS")], merge_state="CLEAN"),
        activity(checks=[("lint", "FAILURE")], merge_state="DIRTY"),
        activity(state="CLOSED")])
    assert watch.main([".", "--pr", PR % 1]) == 0
    url = PR % 1
    assert lines(capsys) == ["%s: check unit failing" % url, "%s: base moved (BEHIND)" % url,
                             "%s: check lint failing" % url, "%s: base moved (DIRTY)" % url, "%s: closed" % url]
    assert slept == [300] * 5


def test_watch_exits_when_every_pr_is_closed(monkeypatch, capsys):
    gh = fakegh.install(monkeypatch)
    one, two = PR % 1, PR % 2
    slept = polls(monkeypatch, gh, [
        lambda g: (activity(one)(g), activity(two)(g)),
        lambda g: (merged(one)(g), activity(two, comments=[("IC_9", "rev")])(g)),
        lambda g: activity(two, comments=[("IC_9", "rev"), ("IC_10", "rev")])(g),
        merged(two)])
    assert watch.main([".", "--pr", one, "--pr", two, "--interval", "7"]) == 0
    assert lines(capsys) == ["%s: merged" % one, "%s: new comment by rev" % two, "%s: new comment by rev" % two,
                             "%s: merged" % two]
    assert slept == [7, 7, 7]
    polled_one = [call for call in gh.calls if call[3] == one]
    assert len(polled_one) == 2


class Killed(Exception):
    """The Monitor's timeout ending a run in its sleep."""


def killed(_gh):
    raise Killed


def test_watch_state_prints_what_arrived_between_runs(tmp_path, monkeypatch, capsys):
    gh = fakegh.install(monkeypatch)
    state, url = str(tmp_path / "watch.json"), PR % 1
    old = [("IC_1", "rev")]
    polls(monkeypatch, gh, [activity(comments=old, checks=[("lint", "FAILURE")]), killed])
    with pytest.raises(Killed):
        watch.main([".", "--pr", url, "--state", state])
    polls(monkeypatch, gh, [
        activity(comments=old + [("IC_2", "rev")], checks=[("lint", "FAILURE"), ("unit", "FAILURE")],
                 merge_state="BEHIND"),
        merged()])
    assert watch.main([".", "--pr", url, "--state", state]) == 0
    assert lines(capsys) == ["%s: new comment by rev" % url, "%s: check unit failing" % url,
                             "%s: base moved (BEHIND)" % url, "%s: merged" % url]


@pytest.mark.parametrize("content", [None, "not json {", "[1, 2]"])
def test_watch_state_missing_or_unreadable_starts_silent(content, tmp_path, monkeypatch, capsys):
    gh = fakegh.install(monkeypatch)
    state, url = tmp_path / "watch.json", PR % 1
    if content is not None:
        state.write_text(content, encoding="utf-8")
    polls(monkeypatch, gh, [
        activity(comments=[("IC_1", "rev")]),
        activity(comments=[("IC_1", "rev"), ("IC_2", "rev")]),
        merged()])
    assert watch.main([".", "--pr", url, "--state", str(state)]) == 0
    assert lines(capsys) == ["%s: new comment by rev" % url, "%s: merged" % url]


def test_watch_keeps_polling_after_a_gh_error(monkeypatch, capsys):
    gh = fakegh.install(monkeypatch)
    url = PR % 1
    gone = lambda g: g.forget(url)  # noqa: E731
    polls(monkeypatch, gh, [
        gone, gone,
        activity(comments=[("IC_1", "rev")]),
        activity(comments=[("IC_1", "rev"), ("IC_2", "rev")]),
        gone, gone,
        activity(comments=[("IC_1", "rev"), ("IC_2", "rev")]),
        merged()])
    assert watch.main([".", "--pr", url]) == 0
    error = "%s: could not read: no pull requests found for %s" % (url, url)
    assert lines(capsys) == [error, "%s: new comment by rev" % url, error, "%s: merged" % url]


def test_watch_reads_the_task_prs(tmp_path, monkeypatch, capsys):
    gh = fakegh.install(monkeypatch)
    root = merge_folder(tmp_path, [repo_entry("skills", tmp_path / "o", main="true")],
                        {"F1.1-a": ("skills", PR % 1, []), "F2.1-b": ("skills", None, []),
                         "F2.2-c": ("skills", PR % 2, [])})
    polls(monkeypatch, gh, [lambda g: (merged(PR % 1)(g), merged(PR % 2)(g))])
    assert watch.main([str(root)]) == 0
    assert sorted(lines(capsys)) == ["%s: merged" % (PR % 1), "%s: merged" % (PR % 2)]


def test_watch_without_a_pr_exits_1(tmp_path, monkeypatch, capsys):
    fakegh.install(monkeypatch)
    root = merge_folder(tmp_path, [repo_entry("skills", tmp_path / "o", main="true")],
                        {"F1.1-a": ("skills", None, [])})
    assert watch.main([str(root)]) == 1
    assert lines(capsys) == ["no PR to watch"]


def test_watch_is_listed_and_documented():
    skill = open(os.path.join(SKILL_DIR, "SKILL.md"), encoding="utf-8").read()
    assert "`watch.py <task> [--pr URL]... [--interval S] [--state FILE]`" in skill
    doc = open(os.path.join(SKILL_DIR, "docs", "watch.md"), encoding="utf-8").read()
    for word in ("baseline", "new comment by", "check <name> failing", "base moved", "could not read",
                 "no PR to watch", "exit"):
        assert word in doc, word
    claude = open(os.path.join(SKILL_DIR, "CLAUDE.md"), encoding="utf-8").read()
    assert re.search(r"^  \| `docs/watch\.md` \|.*\| `watch\.py` \|$", claude, re.M)


@pytest.mark.parametrize("interval", ["0", "-5", "x"])
def test_watch_refuses_an_interval_below_one_second(interval, capsys):
    with pytest.raises(SystemExit):
        watch.main([".", "--pr", PR % 1, "--interval", interval])
