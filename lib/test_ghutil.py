"""ghutil reads a pull request's state and base; the fake answers the way gh does."""
import pytest

from lib import fakegh, ghutil

URL = "https://github.com/o/r/pull/7"


@pytest.mark.parametrize("state,base", [("MERGED", "main"), ("OPEN", "feat/x-m1"), ("CLOSED", "custom")])
def test_pr_merge_reads_state_and_base(monkeypatch, state, base):
    fake = fakegh.install(monkeypatch)
    fake.pr(URL, state, base=base)
    assert ghutil.pr_merge(URL) == {"state": state, "base": base}
    assert fake.calls == [["gh", "pr", "view", URL, "--json", "state,baseRefName"]]


def test_fake_bases_a_pr_on_main_by_default(monkeypatch):
    fakegh.install(monkeypatch).pr(URL, "OPEN")
    assert ghutil.pr_merge(URL)["base"] == "main"


def test_pr_merge_raises_when_gh_cannot_find_it(monkeypatch):
    fakegh.install(monkeypatch)
    with pytest.raises(ghutil.GhError, match="no pull requests found"):
        ghutil.pr_merge(URL)


def test_pr_merge_raises_on_an_unreadable_answer(monkeypatch):
    monkeypatch.setattr(ghutil, "gh", lambda *args: (0, '{"state": "OPEN"}', ""))
    with pytest.raises(ghutil.GhError, match="unreadable answer"):
        ghutil.pr_merge(URL)


def test_fake_refuses_a_command_it_does_not_know(monkeypatch):
    fakegh.install(monkeypatch)
    with pytest.raises(fakegh.UnknownCommand, match="gh pr list"):
        ghutil.gh("pr", "list")


def test_pr_merge_raises_without_gh(monkeypatch):
    def missing(*args, **kwargs):
        raise FileNotFoundError("gh")
    monkeypatch.setattr(ghutil.subprocess, "run", missing)
    with pytest.raises(ghutil.GhError, match="not installed"):
        ghutil.pr_merge(URL)


ACTIVITY = ["gh", "pr", "view", URL, "--json", "state,mergeStateStatus,author,comments,reviews,statusCheckRollup"]


def test_pr_activity_reads_posts_and_failing_checks(monkeypatch):
    fake = fakegh.install(monkeypatch)
    fake.activity(URL, state="OPEN", merge_state="BEHIND", author="owner",
                  comments=[("IC_1", "rev")], reviews=[("PRR_2", "owner")],
                  checks=[("lint", "FAILURE"), ("unit", "SUCCESS"), ("e2e", "TIMED_OUT")],
                  statuses=[("ci/legacy", "ERROR"), ("ci/ok", "SUCCESS")])
    assert ghutil.pr_activity(URL) == {
        "state": "OPEN", "merge_state": "BEHIND", "author": "owner",
        "posts": [{"id": "IC_1", "kind": "comment", "author": "rev"},
                  {"id": "PRR_2", "kind": "review", "author": "owner"}],
        "failing": ["ci/legacy", "e2e", "lint"]}
    assert fake.calls == [ACTIVITY]


def test_pr_activity_reads_a_post_with_no_author(monkeypatch):
    fakegh.install(monkeypatch).activity(URL, comments=[("IC_1", None)])
    assert ghutil.pr_activity(URL)["posts"] == [{"id": "IC_1", "kind": "comment", "author": ""}]


def test_pr_activity_raises_when_gh_cannot_find_it(monkeypatch):
    fakegh.install(monkeypatch)
    with pytest.raises(ghutil.GhError, match="no pull requests found"):
        ghutil.pr_activity(URL)


def test_fake_forgets_a_pr(monkeypatch):
    fake = fakegh.install(monkeypatch)
    fake.pr(URL, "OPEN")
    fake.activity(URL)
    fake.forget(URL)
    for read in (ghutil.pr_merge, ghutil.pr_activity):
        with pytest.raises(ghutil.GhError, match="no pull requests found"):
            read(URL)


def test_pr_activity_raises_on_an_unreadable_answer(monkeypatch):
    monkeypatch.setattr(ghutil, "gh", lambda *args: (0, '{"state": "OPEN"}', ""))
    with pytest.raises(ghutil.GhError, match="unreadable answer"):
        ghutil.pr_activity(URL)
