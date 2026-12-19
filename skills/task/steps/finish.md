# merge, abandon and finish

## merge

Every feature has a PR and a repo has no `merged` in the README header. For a PR still open, read it first: `gh pr view <n> --json mergeStateStatus`, `gh pr checks <n>` and `fetch_comments.py --pr <n>` of `gh-address-comments`. Unresolved threads, a conflict or a base the PR must catch up with (`DIRTY`, `BEHIND`) or a failing check go to `steps/feedback.md`; otherwise the PR waits on its reviewer: say so and stop.

A merged PR closes its own feature, at this step, on the watch's `<url>: merged` (`feedback.md` step 9), or as soon as the user says it merged: `flow.py review <pr-feature>`, `flow.py set <pr-feature> AC1 pass`, then `flow.py finish <pr-feature>`, with `--root <worktree> --specs <task>/.specs`. A finding with no outcome or a fix task not done holds the `finish`: settle it first (`feedback.md` step 4). A milestone PR merged while the task goes on closes only its own feature; `task.py merged` waits until every PR is merged. Journal, commit.

Once each PR is merged, or a local-merge repo's branch is merged into its `target` (see `pr.md`), run `task.py <task> merged`. It writes `merged` on every README repo only when all of them reached their target and no PR's own feature is open; otherwise it writes nothing and prints each PR or branch that has not, and each open PR feature. Journal, commit.

## abandon

When the user stops the task before its merge, ask why, then run `task.py <task> abandon --why <reason>`. Nothing reaches the target, and the open decisions and validations are dropped with the reason. Journal it with `--type abandon`, commit. `status.py` then says `finish` while a worktree remains, and `close` after.

## finish

Runs only once every README repo has `merged`, or the task is abandoned (`status.py` says `finish`); never remove a worktree before. For each repo in the README, offer (**outbound** format, judge category `close`) `git -C <origin> worktree remove <task>/repos/<repo>` and `git -C <origin> branch -d <branch>`. In an abandoned task the branch is not in its target: offer `git -C <origin> tag archive/<slug> <branch>` before `git -C <origin> branch -D <branch>`, so the work can come back. Clear `worktree` in the README header, journal, commit. Then print the command `status.py <task> --next` gives (`/task <slug> close`) and stop: close removes the task folder, so it starts (`close.md`) only when the user asks for it.
