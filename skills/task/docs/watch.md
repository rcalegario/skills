# Watch

For maintainers: what `watch.py` does on its own. Agents follow `../steps/feedback.md`, which runs it in a Monitor; this file explains the behaviour behind it.

`watch.py [task] [--pr URL]... [--interval S] [--state FILE]` polls each PR with one `ghutil.pr_activity` call, then sleeps `S` seconds (default 300, at least 1). Without `--pr` it watches every feature `pr:` of the task, once each.

## Baseline

The first successful read of a PR is its baseline and prints nothing but an end: the comments, reviews, failing checks and merge state already there are not news. When the first read fails, the first read that succeeds is the baseline. The full read of a PR stays in `feedback.md` step 2.

With `--state FILE`, the baseline outlives the run: each PR's baseline in FILE (the comment and review ids, the failing checks and the merge state, as JSON keyed by URL) is the starting point instead of a first read, and FILE is written again after every round of polls, without the PRs that ended. A run the Monitor's timeout kills is then re-armed with the same FILE, and its first read prints what arrived in between. A missing or unreadable FILE, or a PR it does not hold, starts from a first read as without `--state`.

## Lines

Each later read compares with the one before and prints, flushed, one line per change:

| Line | When |
|---|---|
| `<url>: new comment by <login>`, `<url>: new review by <login>` | a comment or review id not in the previous read, by someone other than the PR's author (Claude replies with the owner's account, so its replies print nothing) |
| `<url>: check <name> failing` | a check failing that was not failing in the previous read |
| `<url>: base moved (<state>)` | `mergeStateStatus` turns `BEHIND` or `DIRTY` from any other state |
| `<url>: merged`, `<url>: closed` | the PR is `MERGED` or `CLOSED`; it is not polled again |
| `<url>: could not read: <error>` | gh fails; printed once per streak of failures, and the PR is still polled |

## Exit

- 0 once every watched PR is merged or closed;
- 1 with `no PR to watch` when there is no `--pr` and no feature has a `pr:`;
- 2 on a bad argument (an `--interval` below 1).

A Monitor call ends after at most 30 minutes, so the session re-arms it until the script exits.
