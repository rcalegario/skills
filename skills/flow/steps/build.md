# BUILD

Run `flow.py status <feature>` and take a task from the **frontier** (no commit yet, every blocker `verifying` or `done`). For each task:

1. `set <feature> T<n> doing`.
2. Write the test from the criteria the task covers (use the `tdd` skill where a clear seam exists).
3. Write the minimum code that makes it pass, touching only what the task needs.
4. Run the task's `verify` command, plus typecheck/lint when the project has them, until it is green.
5. Commit the task's code and tests only, with the task's `commit` message, staging files by name.
6. `set <feature> T<n> verifying`. It records `HEAD`, prints the next frontier, and refuses while code changes are uncommitted (with `--specs` inside the repo, only in the folder that holds them). The task is `done` only when the checks of its criteria pass (CLOSE, or earlier for checks you can run now).

**Tests hold the line.** Each test asserts the outcome its criterion names, never the code's internals, and would fail under a plausible wrong implementation. When a test seems wrong, ask the user before changing it (judge category `build-ask`); a red test is fixed in the code, with assertions kept as strict as the criterion.

**Scope.** An idea that is not in a task's criteria goes to `deferred`; a bug outside the task is reported to the user. When a task turns out bigger than planned, or needs a decision the spec did not settle, stop and ask (judge category `build-ask`): split the task (then `check`), or update the spec with the user. A decision the user makes mid-build is written into its file in the turn it arrives.

**Authority.** Approval covers local work and local commits. Push, deploy, and any remote or destructive action need their own explicit go-ahead (**outbound** format).
