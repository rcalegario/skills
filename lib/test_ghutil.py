"""ghutil reads a pull request's state; the fake answers the way gh does."""
import pytest

from lib import fakegh, ghutil

URL = "https://github.com/o/r/pull/7"


@pytest.mark.parametrize("state", ["MERGED", "OPEN", "CLOSED"])
def test_pr_state_reads_the_state(monkeypatch, state):
    fake = fakegh.install(monkeypatch)
    fake.pr(URL, state)
    assert ghutil.pr_state(URL) == state
    assert fake.calls == [["gh", "pr", "view", URL, "--json", "state,mergedAt"]]


def test_pr_state_raises_when_gh_cannot_find_it(monkeypatch):
    fakegh.install(monkeypatch)
    with pytest.raises(ghutil.GhError, match="no pull requests found"):
        ghutil.pr_state(URL)


def test_fake_refuses_a_command_it_does_not_know(monkeypatch):
    fakegh.install(monkeypatch)
    with pytest.raises(fakegh.UnknownCommand, match="gh pr list"):
        ghutil.gh("pr", "list")


def test_pr_state_raises_without_gh(monkeypatch):
    def missing(*args, **kwargs):
        raise FileNotFoundError("gh")
    monkeypatch.setattr(ghutil.subprocess, "run", missing)
    with pytest.raises(ghutil.GhError, match="not installed"):
        ghutil.pr_state(URL)
