# review

1. Run every pending validation the user can run now and record each with `task.py validate`. Ask before anything that touches a shared environment (**outbound** format).
2. Run `status.py --gate pr`. Each item not `concluded` gets a `pr_note` the user agrees to (**question** format: why it stays open, where it will be proven), or goes back to the step it needs.
3. Run `/flow` CLOSE (`steps/close.md`) on every feature not yet `done`: its checks prove the code; the validations here prove the story. Give CLOSE the goal sentence it passes as `--goal` in its `independent` call: the `vision` of `roadmap.yaml` in one sentence or, without a roadmap, the README's Problem.
4. **Branch reviews after every feature closed.** When every feature is already `done` and no `review.yaml` of the task holds an `independent-review` finding or `independent` in its `axes`, the stage reviews never ran. Create a fix-up feature to carry them: `flow.py new <F-id>-branch-review --title "Branch reviews" --size S --repo <repo> --stage-reviews`, then `approve <F-id>-branch-review spec` with no tasks. Though S, it takes `/flow`'s full CLOSE (`steps/close.md`), not the S path; its row there runs only the missing stage calls, on its own `review.yaml`, with the goal sentence of step 3 as `--goal`. Each `fix` becomes a task of this feature covering its `AC1`, and it ends with `finish` like any other.

For a finding or an idea that is an improvement out of the task's scope, propose a follow-up next to its outcome and, on a yes, record it with `task.py new follow-up`.

Done when `status.py --gate pr` has no failures.
