# CLOSE

M and L; the S path is in the router.

1. `review <feature>` (it refuses while a task is open). Run the `test` suite once. A failure is fixed in its own commit, and the suite runs again.
2. Every `test` check whose test passed: `set <feature> AC<n> pass`.
3. Review the diff since `base` (fetch first), along two separate axes:
   - **Spec**: criteria missing or partial, behaviour nobody asked for, criteria that look implemented but wrong. The spec is `spec.md` plus `feature.yaml`.
   - **Standards**: breaches of the project's documented standards (its `CLAUDE.md` / `AGENTS.md` files and coding-standards docs).

   Invoke the `code-review` skill with `base`, the paths to `spec.md` and `feature.yaml`, and `--feature <feature> --root <root> --specs <specs>` (the same values as your `flow.py` calls): it records every finding in `review.yaml` itself, or a clean review.
4. Comments left on the PR are findings too: read them (`gh api repos/<owner>/<repo>/pulls/<n>/comments`, and `issues/<n>/comments` for general ones), and record each with `--source pr-comment --comment-id <id>`. Then give each finding its outcome with `finding <feature> R-n --action fix --task T<n>` or `--action wontfix --reason R`: a `fix` adds a task first (same BUILD loop); a `wontfix` carries a `reason` the user agreed to (**question** format). One round: after the fixes, run the suite again, and there is no second review.
5. **Manual checks.** Present the `manual` checks in the **checklist** format, and wait. Record each one with `set <feature> AC<n> pass|fail` as the user reports. A `fail` is fixed (a task, same loop) and checked again.
6. `finish <feature>`: it refuses while a task is not `done`, a check is not `pass`, `review.yaml` is missing, or a finding has no outcome.

Done when: `finish` exits 0. Report in a few lines: the criteria proved by tests, the ones the user confirmed, anything deferred. A lesson that will matter in later features is proposed to the user as a line in the right `CLAUDE.md` / `AGENTS.md`.
