#!/usr/bin/env python3
"""watch.py - watches a task's open PRs and prints one line per change, for a Monitor to wake the session.

Usage:
    python watch.py [task] [--pr URL]... [--interval SECONDS] [--state FILE]

Behaviour for maintainers in ../docs/watch.md.
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))

import status  # noqa: E402  (script folder is on sys.path)
from lib import ghutil  # noqa: E402
from lib import modules  # noqa: E402

target = modules.load(os.path.join(HERE, "target.py"), "task_target")

DEFAULT_INTERVAL = 300
ENDED = {"MERGED": "merged", "CLOSED": "closed"}
MOVED = ("BEHIND", "DIRTY")
SLEEP = time.sleep


class Watched:
    """One PR: what its last successful read showed, and whether the last read failed."""

    def __init__(self, url, saved=None):
        self.url = url
        self.seen = None
        self.failing = set()
        self.merge_state = None
        self.erred = False
        if isinstance(saved, dict):
            self.seen = set(saved.get("seen") or [])
            self.failing = set(saved.get("failing") or [])
            self.merge_state = saved.get("merge_state")

    def baseline(self):
        return {"seen": sorted(self.seen), "failing": sorted(self.failing), "merge_state": self.merge_state}

    def poll(self):
        """(lines, ended): the lines this read adds, and whether the PR is now merged or closed."""
        try:
            pr = ghutil.pr_activity(self.url)
        except ghutil.GhError as exc:
            out = [] if self.erred else ["%s: could not read: %s" % (self.url, exc)]
            self.erred = True
            return out, False
        self.erred = False
        if pr["state"] in ENDED:
            return ["%s: %s" % (self.url, ENDED[pr["state"]])], True
        others = [p for p in pr["posts"] if p["author"] != pr["author"]]
        out = []
        if self.seen is not None:
            out += ["%s: new %s by %s" % (self.url, p["kind"], p["author"]) for p in others if p["id"] not in self.seen]
            out += ["%s: check %s failing" % (self.url, name) for name in pr["failing"] if name not in self.failing]
            if pr["merge_state"] in MOVED and pr["merge_state"] != self.merge_state:
                out.append("%s: base moved (%s)" % (self.url, pr["merge_state"]))
        self.seen = {p["id"] for p in pr["posts"]}
        self.failing = set(pr["failing"])
        self.merge_state = pr["merge_state"]
        return out, False


def task_prs(task):
    """Every feature `pr:` of the task, in feature order, once each."""
    root = target.resolve(task).folder
    urls = [str(f["pr"]) for _, f in sorted(status.Task(root).features.items()) if f.get("pr")]
    return list(dict.fromkeys(urls))


def load_state(path):
    """{url: baseline} saved by an earlier run; {} when the file is missing or unreadable."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_state(path, watched):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({pr.url: pr.baseline() for pr in watched if pr.seen is not None}, f)


def interval(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be at least 1 second")
    return value


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("task", nargs="?", default=".")
    ap.add_argument("--pr", action="append", help="a PR to watch; every feature pr: of the task when none is given")
    ap.add_argument("--interval", type=interval, default=DEFAULT_INTERVAL, help="seconds between polls")
    ap.add_argument("--state", help="a file keeping each PR's baseline across runs")
    args = ap.parse_args(argv)
    urls = args.pr or task_prs(args.task)
    if not urls:
        print("no PR to watch")
        return 1
    saved = load_state(args.state) if args.state else {}
    watched = [Watched(url, saved.get(url)) for url in urls]
    while True:
        for pr in list(watched):
            lines, ended = pr.poll()
            for line in lines:
                print(line, flush=True)
            if ended:
                watched.remove(pr)
        if args.state:
            save_state(args.state, watched)
        if not watched:
            return 0
        SLEEP(args.interval)


if __name__ == "__main__":
    sys.exit(main())
