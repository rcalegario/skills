"""A fake gh for tests: answers what ghutil.py asks, in memory, without starting a process.

    fake = fakegh.install(monkeypatch)        # ghutil.gh now talks to the fake
    fake.pr("https://github.com/o/r/pull/1", "MERGED")

Answers `pr view <url> --json state,mergedAt` for the pull requests it was given, and fails like gh
("no pull requests found") for any other url. Any other command raises UnknownCommand, so a new gh call
fails its test instead of getting a wrong answer. `calls` lists the commands it answered.
"""
import json
import subprocess
import types

from lib import ghutil


class UnknownCommand(Exception):
    pass


class FakeGh:
    def __init__(self):
        self.prs = {}  # url -> state
        self.calls = []

    def pr(self, url, state):
        """A pull request at `url` in `state` (MERGED, OPEN or CLOSED)."""
        self.prs[url] = state

    def run(self, args, **_):
        args = list(args)
        if args[:3] != ["gh", "pr", "view"] or args[4:] != ["--json", "state,mergedAt"] or len(args) != 6:
            raise UnknownCommand(" ".join(args))
        self.calls.append(args)
        url = args[3]
        if url not in self.prs:
            return _result(1, "", "no pull requests found for %s" % url)
        state = self.prs[url]
        merged_at = "2026-01-01T00:00:00Z" if state == "MERGED" else None
        return _result(0, json.dumps({"mergedAt": merged_at, "state": state}) + "\n")


def install(monkeypatch):
    """Point ghutil at a new FakeGh for this test; return the fake."""
    fake = FakeGh()
    fake_subprocess = types.SimpleNamespace(run=fake.run, PIPE=subprocess.PIPE, DEVNULL=subprocess.DEVNULL)
    monkeypatch.setattr(ghutil, "subprocess", fake_subprocess)
    return fake


def _result(code, out, err=""):
    return types.SimpleNamespace(returncode=code, stdout=out, stderr=err)
