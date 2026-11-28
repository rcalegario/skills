# review

1. Run every pending validation the user can run now and record each with `task.py validate`. Ask before anything that touches a shared environment (**outbound** format).
2. Run `status.py --gate pr`. Each item not `concluded` gets a `pr_note` the user agrees to (**question** format: why it stays open, where it will be proven), or goes back to the step it needs.
3. Run `/flow` CLOSE (`steps/close.md`) on every feature not yet `done`: its checks prove the code; the validations here prove the story.

Done when `status.py --gate pr` has no failures.
