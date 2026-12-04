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


def pr_state(url):
    """The state of the pull request at `url`: MERGED, OPEN or CLOSED. Raises GhError when gh cannot tell."""
    code, out, err = gh("pr", "view", url, "--json", "state,mergedAt")
    if code != 0:
        raise GhError(err or "gh exited with %d" % code)
    try:
        state = json.loads(out)["state"]
    except (ValueError, KeyError, TypeError):
        raise GhError("unreadable answer: %s" % out)
    return state
