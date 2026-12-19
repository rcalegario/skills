"""ghutil reads a pull request's state, branches and merge commit, and whether a commit is in a branch;
the fake answers the way gh does."""
import pytest

from lib import fakegh, ghutil

URL = "https://github.com/o/r/pull/7"
SHA = "f434d0e1234567890abcdef1234567890abcdef0"
MERGED_AT = "2026-12-16T10:47:53Z"


@pytest.mark.parametrize("state,base,merge_commit,merged_at", [
    ("MERGED", "claim-publish", SHA, MERGED_AT), ("OPEN", "feat/x-m1", None, None), ("CLOSED", "custom", None, None)])
def test_pr_merge_reads_state_base_head_and_merge(monkeypatch, state, base, merge_commit, merged_at):
    fake = fakegh.install(monkeypatch)
    fake.pr(URL, state, base=base, head="workers", merge_commit=merge_commit, merged_at=merged_at)
    assert ghutil.pr_merge(URL) == {"state": state, "base": base, "head": "workers",
                                    "merge_commit": merge_commit, "merged_at": merged_at}
    assert fake.calls == [["gh", "pr", "view", URL, "--json", "state,baseRefName,headRefName,mergeCommit,mergedAt"]]


def test_pr_merge_raises_when_a_merged_pr_has_no_merge_commit(monkeypatch):
    answer = '{"state": "MERGED", "baseRefName": "main", "headRefName": "x", "mergeCommit": null, "mergedAt": null}'
    monkeypatch.setattr(ghutil, "gh", lambda *args: (0, answer, ""))
    with pytest.raises(ghutil.GhError, match="unreadable answer"):
        ghutil.pr_merge(URL)


def test_fake_bases_a_pr_on_main_and_gives_a_merged_one_a_merge_commit(monkeypatch):
    fake = fakegh.install(monkeypatch)
    fake.pr(URL, "MERGED")
    pr = ghutil.pr_merge(URL)
    assert pr["base"] == "main" and pr["merge_commit"] and pr["merged_at"]


@pytest.mark.parametrize("status,inside", [("behind", True), ("identical", True), ("ahead", False),
                                           ("diverged", False)])
def test_in_branch_reads_the_compare_status(monkeypatch, status, inside):
    fake = fakegh.install(monkeypatch)
    fake.compare("o/r", "main", SHA, status)
    assert ghutil.in_branch("o/r", SHA, "main") is inside
    assert fake.calls == [["gh", "api", "repos/o/r/compare/main...%s" % SHA, "--jq", ".status"]]


def test_in_branch_raises_when_gh_fails(monkeypatch):
    fakegh.install(monkeypatch)
    with pytest.raises(ghutil.GhError, match="HTTP 404"):
        ghutil.in_branch("o/r", SHA, "main")


def test_in_branch_raises_on_an_unknown_status(monkeypatch):
    monkeypatch.setattr(ghutil, "gh", lambda *args: (0, "sideways", ""))
    with pytest.raises(ghutil.GhError, match="unreadable answer: sideways"):
        ghutil.in_branch("o/r", SHA, "main")


@pytest.mark.parametrize("url,repo", [(URL, "o/r"), ("https://github.com/acme/app/pull/145/", "acme/app")])
def test_repo_of_reads_the_pr_url(url, repo):
    assert ghutil.repo_of(url) == repo


def test_repo_of_raises_on_a_url_that_is_no_pr():
    with pytest.raises(ghutil.GhError, match="not a pull request URL"):
        ghutil.repo_of("https://github.com/o/r/issues/7")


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
