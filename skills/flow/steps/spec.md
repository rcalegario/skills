# SIZE and SPEC

## Size

| Size | Shape | Files | Grill | Approvals | Close |
|---|---|---|---|---|---|
| **S** | ≤3 files, one sentence | none: a 1–3 step plan in chat (**plan** format, judge category `spec`) | never | one "yes" in chat | affected tests green, commit |
| **M** | clear feature, ≤8 tasks | `spec.md` + `feature.yaml` | offer once | one (spec and tasks together) | suite, checks, review |
| **L** | several components or an architectural decision | `spec.md` + `feature.yaml`, `design.md` when a choice needs explaining | by default | two (spec, then tasks) | suite, checks, review |

An S plan that grows past 3 steps becomes M.

**One feature, one small PR.** A feature is delivered by one PR, and it stays within the size the project recommends (its `CONTRIBUTING.md`; without one, the limit in the `task` skill's `fallback/contributing.md`). When the diff would pass it, split the feature at SIZE, or stack PRs. This skill does not repeat the number: read it from that source.

**Escalate** when any of these shows up, at sizing or once the task list is drafted:

- more than 8 tasks;
- many decisions still open after the first round of questions;
- a new domain, with no similar code in the repo to follow;
- auth, payments, money, concurrency, or migrating real data;
- other people depend on the result, or a screen must match a given design pixel for pixel;
- criteria only a human can prove in a real environment (UAT).

Say which signal fired, then suggest, in this order: (1) **split** into features that fit M or L, proposing the cut (and the matching roadmap change, when there is a roadmap); (2) when splitting does not remove the risk, move to the official [tlc-spec-driven](https://github.com/tech-leads-club/agent-skills/tree/main/packages/skills-catalog/skills/%28development%29/tlc-spec-driven). The user decides (**question** format, one option per path). A chosen split changes the roadmap, which then gets its own **plan** stop.

## SPEC (M and L)

1. Read the relevant code and docs. With a roadmap, start from a feature `flow.py roadmap` lists as ready, or the one the user names. Check the project's docs for the feature naming rule; default to `<roadmap id>-<slug>` (`F1.1-csv-export`), or a short kebab-case slug without a roadmap.
2. List the **assumptions** you are making, each with where it came from, in the **Assumptions** list of the first question round.

3. Ask the user's decisions in one round (L: in rounds, each round asking every question whose prerequisites are settled), in the **question** format.
   Turn vague words into concrete ones ("fast" → "under 1 s for 1,000 rows"). Write each answer into its file in the turn it arrives: a criterion, an `Out of scope` line, or a `Notes` entry.
4. Run `flow.py new <feature> ...`: it creates `.specs/features/<feature>/` with `spec.md` (from `<skill-dir>/templates/spec.md`) and a draft `feature.yaml` that you then fill: each empty list carries a commented example of one item with every required field. `spec.md` is the prose for people; everything the script checks lives in `feature.yaml`. Each fact lives in one of them, never both.
5. Write the criteria (below). Re-read the request sentence by sentence: each sentence lands on a criterion, an `Out of scope` line, or a question.
6. Write the tasks and checks (below). For L, only after the spec is approved.
7. **Grill by size.** M: when the draft passes `check`, offer once: "Want me to grill this spec first?" and run the `grilling` skill on a yes. L: run `grilling` before presenting. Bound it to this feature's behaviour and scope; the architecture is `design.md`'s job.
8. Run `flow.py check <feature>` until it exits 0. Present it in the **plan** format (judge category `spec`): the criteria, and (M, or L at its second stop) the tasks and the checks. Stop.

Done when: `check` exits 0, the summary is in chat, and the turn ended waiting for the user. On the approval: `approve <feature> spec` (M approves both; L then writes the tasks and stops again for `approve <feature> tasks`).

`.specs/` is working state. Keep it out of task commits; when the project git-ignores it, content search skips it, so read the file by its explicit path.

### Criteria

Each criterion is one line with one observable outcome, in one of four shapes:

| Shape | Use for | Example |
|---|---|---|
| `WHEN <trigger> THEN <result>` | a response to an action or event | WHEN the user clicks "Export" THEN a CSV of the filtered rows downloads |
| `IF <error> THEN <result>` | failures, invalid input, empty states | IF the list is empty THEN the page shows "Nothing to export" |
| `WHILE <state>, WHEN <trigger> THEN <result>` | behaviour that holds only in a state | WHILE an import runs, WHEN the user opens Export THEN the button is disabled |
| `ALWAYS <invariant>` | a rule that always holds | ALWAYS amounts are stored in cents |

- One outcome per criterion; two behaviours are two criteria.
- Concrete values: the exact message, the status code, the limit.
- For each WHEN, ask what the IF is: the error, the empty case, the duplicate. That is the criterion most often missing.
- A criterion that exists to save time (a skip, a cache, a check before the work) names the measurement showing the step it saves costs more than its check. Without one, a spike task measures it first (see **Riskiest first**), or the criterion is dropped.

### Tasks

- **Tracer bullets.** Each task is a thin vertical slice through every layer it needs (data, logic, UI, test) that works on its own. Slice by behaviour, never by layer.
- A refactor that makes the next task easy comes first, as its own task.
- **Riskiest first.** Among tasks that can start, lead with the one you are least sure works: a library or service the project never used, a data shape other tasks build on, a performance doubt, the part the user hesitated on. When the doubt is too big for a task, add a spike task before it (`prototype` skill) so the plan changes before the rest is built.
- `blocked_by` lists only the tasks that truly gate this one.
- **`commit`** is the final message, written now so the user approves it with the task. Match the repo: run `git log -n 10 --oneline` and copy its prefix style and language. The subject says why the change matters, not which files it touches.
- `repo` (optional) is the path of the repo this task commits to, when it is not `--root` (a task that edits another repo, such as a docs repo). `set ... verifying` and `check` look for its commit there.
- `verify` runs this task's tests; `test` (top level) runs the whole suite, read from the repo (`package.json`, `Makefile`, `pyproject.toml`, CI config).

### Checks

Every criterion gets a check that proves it:

- **`test`**: names the automated test that fails when the criterion is false (`file > test name`). Use it whenever the project has tests and the criterion is reachable from them.
- **`manual`**: the steps the user follows to see the outcome. Use it for what tests cannot reach: look and feel, a real browser, a file opening in another app.

A project with no test setup gets all-manual checks (and needs no `test` command); say so when presenting.

### feature.yaml and review.yaml

The fields of `feature.yaml` are the commented examples `new` writes; `review.yaml` is written only by `flow.py finding` (CLOSE). Their full schemas are in `<skill-dir>/docs/feature-yaml.md` and `<skill-dir>/docs/review-yaml.md`, for whoever maintains the scripts.

### spec.md and design.md

`spec.md` holds the rest: Problem, Assumptions, Out of scope and Notes (decisions taken along the way; for M, the design in a few lines). `check` refuses an approved M or L feature whose `spec.md` is missing or still has a `TODO`.

For L, `design.md` sits next to them only when a choice needs explaining (a new module, a data model, a library, a flow across components): the components touched, the data shape, the chosen option and the one you rejected with why. Ask the user only about choices that change what they will see or maintain.

`spec.md` and `design.md` are for the user to read: where a shape, a flow or a change is the point, show it with the visuals in `<skill-dir>/reference/visuals.md` (call tree, file tree, `diff`, Mermaid) instead of describing it.
