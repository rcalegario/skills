# review

1. Run every pending validation the user can run now and record each with `task.py validate`. Ask before anything that touches a shared environment (**outbound** format).
2. Run `status.py --gate pr`. Each item not `concluded` gets a `pr_note` the user agrees to (**question** format: why it stays open, where it will be proven), or goes back to the step it needs.
3. Run `/flow` CLOSE (`steps/close.md`) on every feature not yet `done`: its checks prove the code; the validations here prove the story. Inside a task CLOSE runs no independent review: the pr step runs it on the PR's own body and diff (`steps/pr.md` step 3).
4. **Hygiene after every feature closed.** When every feature is already `done` and the features of a milestone hold no hygiene review (no `hygiene-review` finding and no `hygiene` in the `axes` of their `review.yaml`), it never ran. Create a fix-up feature to carry it: `flow.py new <F-id>-branch-review --title "Branch reviews" --size S --repo <repo> --stage-reviews`, then `approve <F-id>-branch-review spec` with no tasks. Though S, it takes `/flow`'s full CLOSE (`steps/close.md`), not the S path; its row there runs only the missing hygiene calls, on its own `review.yaml`. Each `fix` becomes a task of this feature covering its `AC1`, and it ends with `finish` like any other.

For a finding or an idea that is an improvement out of the task's scope, propose a follow-up next to its outcome and, on a yes, record it with `task.py new follow-up`.

Done when the Step reads `pr` (`status.py`): every item is `concluded` or has its `pr_note`. The round check of `status.py --gate pr` runs at the pr step, once the PR's own feature exists.
