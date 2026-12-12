"""Asking GitHub through the gh CLI."""
import json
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
    """{state, base} of the pull request at `url`: its state (MERGED, OPEN or CLOSED) and the branch it
    targets. Raises GhError when gh cannot tell."""
    return _view(url, "state,baseRefName", lambda answer: {"state": answer["state"], "base": answer["baseRefName"]})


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
    code, out, err = gh("pr", "view", url, "--json", fields)
    if code != 0:
        raise GhError(err or "gh exited with %d" % code)
    try:
        return read(json.loads(out))
    except (ValueError, KeyError, TypeError):
        raise GhError("unreadable answer: %s" % out)


def _login(item):
    return (item.get("author") or {}).get("login") or ""
