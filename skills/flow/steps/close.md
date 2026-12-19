# CLOSE

M and L, and a **stage-reviews** feature (`new --stage-reviews`, `kind: stage-reviews` in its `feature.yaml`): the S fix-up that carries the stage reviews when every other feature closed before them (`task` review). Any other S takes the S path in the router. A stage-reviews feature is approved with no tasks, and `review` takes it from `approved`.

1. `review <feature>` (it refuses while a task is open). Run the `test` suite once. A failure is fixed in its own commit, and the suite runs again.
2. Every `test` check whose test passed: `set <feature> AC<n> pass`.
3. Review the diff since `base` (fetch first), along two separate axes:
   - **Spec**: criteria missing or partial, behaviour nobody asked for, criteria that look implemented but wrong. The spec is `spec.md` plus `feature.yaml`.
   - **Standards**: breaches of the project's documented standards (its `CLAUDE.md` / `AGENTS.md` files and coding-standards docs).

   Invoke the `code-review` skill with `base`, the paths to `spec.md` and `feature.yaml`, and `--feature <feature> --root <root> --specs <specs>` (the same values as your `flow.py` calls): it records every finding in `review.yaml` itself, or a clean review.

   **Stage reviews.** The feature that ends a milestone or the branch also carries the reviews of that stage. Each diff range is its own `code-review` call with `--reviews`, with the same `--feature --root --specs`, so every finding lands in this feature's `review.yaml` and its fixes become this feature's tasks. Read `flow.py roadmap` first:

   | This feature is | Calls |
   |---|---|
   | a stage-reviews feature (the rows below do not apply) | only the missing stage calls, and no `spec,standards` (it has no diff of its own): `--reviews hygiene` from the start of each milestone whose features hold no `hygiene` review (the branch base, with no roadmap), and, when `/flow` is used alone, `--reviews independent --goal "<goal sentence>"` from the branch base when no feature holds an `independent` review |
   | mid-milestone (another feature of its milestone is not `done`) | `--reviews spec,standards` from `base`, nothing else |
   | the one completing its milestone (every other feature of the milestone is `done`) | + `--reviews hygiene` from the milestone start: the `base` of the milestone's first feature in roadmap order |
   | the last open feature of the branch (every other roadmap feature is `done`) | + `--reviews independent --goal "<goal sentence>"` from the branch base, when `/flow` is used alone |
   | the last feature, with no roadmap (every other feature folder under the specs is `done`; `flow.py status <feature>` on each) | + `--reviews hygiene`, and `--reviews independent --goal "<goal sentence>"` when `/flow` is used alone, both from the branch base |

   - The branch base is `git merge-base <target> HEAD`, where `<target>` is the branch the PR will target: the one the repo documents, else its default branch.
   - Inside a `/task` task (its specs live in a task folder) CLOSE makes no `independent` call, in any row: the task's pr step runs it on the PR's own body and diff.
   - The goal sentence is one sentence of what the branch delivers and for whom, passed as `--goal` in the `independent` call: the roadmap's `vision`, else the feature's `title`.
   - The last feature of the branch also completes its milestone, so it makes all three calls (two inside a task).
4. Comments left on the PR are findings too: read them (`gh api repos/<owner>/<repo>/pulls/<n>/comments`, and `issues/<n>/comments` for general ones), and record each with `--source pr-comment --comment-id <id>`. Then show every finding of `review.yaml` in the **review** format (judge category `findings`), each with its outcome proposed by severity, and wait. On the user's answer, give each finding its outcome with `finding <feature> R-n --action fix --task T<n>` or `--action wontfix --reason R`: a `fix` adds a task first (same BUILD loop); a `wontfix` carries the `reason` the user agreed to. One round: after the fixes, run the suite again, and there is no second review.
5. **Manual checks.** Present the `manual` checks in the **checklist** format (judge category `manual-checks`), and wait. Record each one with `set <feature> AC<n> pass|fail` as the user reports. A `fail` is fixed (a task, same loop) and checked again.
6. `finish <feature>`: it refuses while a task is not `done`, a check is not `pass`, `review.yaml` is missing, or a finding has no outcome.

Done when: `finish` exits 0. Report in a few lines: the criteria proved by tests, the ones the user confirmed, anything deferred. A lesson that will matter in later features is proposed to the user as a line in the right `CLAUDE.md` / `AGENTS.md`.

**Inside a `/task` task** (its specs live in a task folder), once `finish` exits 0 and the task folder is journalled and committed, print the command the task skill's `status.py <task> --next` gives and tell the user to open a new session with it (`/clear`, then the command). End the session there: start no next feature.
