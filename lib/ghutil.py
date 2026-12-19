"""Asking GitHub through the gh CLI."""
import json
import re
import subprocess


class GhError(Exception):
    """gh failed or answered something unreadable; the message says what."""


def gh(*args):
    """(exit code, stripped stdout, stripped stderr) of `gh <args>`."""
    try:
        proc = subprocess.run(["gh"] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              stdin=subprocess.DEVNULL, universal_newlines=True)
    except FileNotFoundError:
        return 127, "", "gh is not installed"
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def pr_merge(url):
    """{state, base, head, merge_commit, merged_at} of the pull request at `url`: its state (MERGED, OPEN or
    CLOSED), the branches it targets and comes from, and once merged its merge commit's oid and ISO merge time
    (None before). Raises GhError when gh cannot tell, or a MERGED one has no merge commit."""
    return _view(url, "state,baseRefName,headRefName,mergeCommit,mergedAt", _merge)


def _merge(answer):
    merge_commit = (answer["mergeCommit"] or {}).get("oid")
    if answer["state"] == "MERGED" and not merge_commit:
        raise KeyError("mergeCommit")
    return {"state": answer["state"], "base": answer["baseRefName"], "head": answer["headRefName"],
            "merge_commit": merge_commit, "merged_at": answer["mergedAt"]}


PR_URL = re.compile(r"^https://[^/]+/([^/]+/[^/]+)/pull/\d+/?$")


def repo_of(url):
    """The `owner/name` of the pull request at `url`; GhError when `url` is not a pull request URL."""
    match = PR_URL.match(url)
    if not match:
        raise GhError("not a pull request URL: %s" % url)
    return match.group(1)


IN_BRANCH = {"behind": True, "identical": True, "ahead": False, "diverged": False}


def in_branch(repo, sha, branch):
    """Whether commit `sha` of `repo` (owner/name) is in `branch`, from GitHub's compare API, with no clone.
    Raises GhError when gh fails or answers another status."""
    status = _run("api", "repos/%s/compare/%s...%s" % (repo, branch, sha), "--jq", ".status")
    if status not in IN_BRANCH:
        raise GhError("unreadable answer: %s" % status)
    return IN_BRANCH[status]


FAILED_CHECK = {"FAILURE", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE", "ERROR"}


def pr_activity(url):
    """{state, merge_state, author, posts, failing} of the pull request at `url`: its state, its
    mergeStateStatus, its author's login, each comment and review as {id, kind, author}, and the sorted
    names of its failing checks. Raises GhError when gh cannot tell."""
    return _view(url, "state,mergeStateStatus,author,comments,reviews,statusCheckRollup", _activity)


def _activity(answer):
    posts = [{"id": post["id"], "kind": kind, "author": _login(post)}
             for key, kind in (("comments", "comment"), ("reviews", "review")) for post in answer[key]]
    failing = sorted(check.get("name") or check.get("context") for check in answer["statusCheckRollup"]
                     if (check.get("conclusion") or check.get("state")) in FAILED_CHECK)
    return {"state": answer["state"], "merge_state": answer["mergeStateStatus"], "author": _login(answer),
            "posts": posts, "failing": failing}


def _view(url, fields, read):
    """read(answer) of `gh pr view <url> --json <fields>`; GhError when gh fails or the answer does not fit."""
    out = _run("pr", "view", url, "--json", fields)
    try:
        return read(json.loads(out))
    except (ValueError, KeyError, TypeError):
        raise GhError("unreadable answer: %s" % out)


def _run(*args):
    """The stdout of `gh <args>`; GhError when gh fails."""
    code, out, err = gh(*args)
    if code != 0:
        raise GhError(err or "gh exited with %d" % code)
    return out


def _login(item):
    return (item.get("author") or {}).get("login") or ""
