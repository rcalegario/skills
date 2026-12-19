"""A fake gh for tests: answers what ghutil.py asks, in memory, without starting a process.

    fake = fakegh.install(monkeypatch)        # ghutil.gh now talks to the fake
    fake.pr("https://github.com/o/r/pull/1", "MERGED", base="main")
    fake.activity("https://github.com/o/r/pull/1", comments=[("IC_1", "rev")], checks=[("lint", "FAILURE")])
    fake.compare("o/r", "main", "<sha>", "behind")

Answers `pr view <url> --json state,baseRefName,headRefName,mergeCommit,mergedAt` (`pr`) and `pr view <url>
--json state,mergeStateStatus,author,comments,reviews,statusCheckRollup` (`activity`) for the pull requests it
was given, and fails like gh ("no pull requests found") for any other url; answers `api repos/<repo>/compare/
<base>...<head> --jq .status` (`compare`) for the comparisons it was given, and fails like gh ("HTTP 404") for
any other. Any other command raises UnknownCommand, so a new gh call fails its test instead of getting a wrong
answer. `calls` lists the commands it answered.
"""
import json
import subprocess
import types

from lib import ghutil

MERGE_FIELDS = "state,baseRefName,headRefName,mergeCommit,mergedAt"
ACTIVITY_FIELDS = "state,mergeStateStatus,author,comments,reviews,statusCheckRollup"
MERGE_COMMIT = "0123456789abcdef0123456789abcdef01234567"
MERGED_AT = "2026-01-01T00:00:00Z"


class UnknownCommand(Exception):
    pass


class FakeGh:
    def __init__(self):
        self.answers = {MERGE_FIELDS: {}, ACTIVITY_FIELDS: {}}  # fields -> url -> JSON answer
        self.compares = {}  # api path -> status
        self.calls = []

    def pr(self, url, state, base="main", head="feat/x", merge_commit=None, merged_at=None):
        """A pull request at `url` in `state` (MERGED, OPEN or CLOSED), from the branch `head` into `base`;
        a MERGED one carries `merge_commit` and `merged_at`, or MERGE_COMMIT and MERGED_AT when left out."""
        merged = state == "MERGED"
        self.answers[MERGE_FIELDS][url] = {
            "state": state, "baseRefName": base, "headRefName": head,
            "mergeCommit": {"oid": merge_commit or MERGE_COMMIT} if merged else None,
            "mergedAt": (merged_at or MERGED_AT) if merged else None}

    def compare(self, repo, base, head, status):
        """GitHub's compare of `head` against `base` in `repo` (owner/name) answers `status`: behind or identical
        when `head` is in `base`, ahead or diverged when it is not."""
        self.compares["repos/%s/compare/%s...%s" % (repo, base, head)] = status

    def activity(self, url, state="OPEN", merge_state="CLEAN", author="owner", comments=(), reviews=(),
                 checks=(), statuses=()):
        """What the pull request at `url` shows: comments and reviews as (id, author login or None),
        check runs as (name, conclusion) and commit statuses as (context, state)."""
        def posts(items):
            return [{"id": ident, "author": {"login": login} if login else None} for ident, login in items]
        rollup = ([{"__typename": "CheckRun", "name": name, "conclusion": conclusion} for name, conclusion in checks]
                  + [{"__typename": "StatusContext", "context": name, "state": st} for name, st in statuses])
        self.answers[ACTIVITY_FIELDS][url] = {
            "state": state, "mergeStateStatus": merge_state, "author": {"login": author},
            "comments": posts(comments), "reviews": posts(reviews), "statusCheckRollup": rollup}

    def forget(self, url):
        """From now on gh finds no pull request at `url`, as after a deleted repo or a network error."""
        for answers in self.answers.values():
            answers.pop(url, None)

    def run(self, args, **_):
        args = list(args)
        if args[:2] == ["gh", "api"] and args[3:] == ["--jq", ".status"]:
            self.calls.append(args)
            status = self.compares.get(args[2])
            if status is None:
                return _result(1, "", "gh: Not Found (HTTP 404)")
            return _result(0, status + "\n")
        if args[:3] != ["gh", "pr", "view"] or len(args) != 6 or args[4] != "--json" or args[5] not in self.answers:
            raise UnknownCommand(" ".join(args))
        self.calls.append(args)
        url = args[3]
        answer = self.answers[args[5]].get(url)
        if answer is None:
            return _result(1, "", "no pull requests found for %s" % url)
        return _result(0, json.dumps(answer) + "\n")


def install(monkeypatch):
    """Point ghutil at a new FakeGh for this test; return the fake."""
    fake = FakeGh()
    fake_subprocess = types.SimpleNamespace(run=fake.run, PIPE=subprocess.PIPE, DEVNULL=subprocess.DEVNULL)
    monkeypatch.setattr(ghutil, "subprocess", fake_subprocess)
    return fake


def _result(code, out, err=""):
    return types.SimpleNamespace(returncode=code, stdout=out, stderr=err)
