# Step

For maintainers: what the `task` scripts do on their own. Agents follow `../reference/format.md`; this file explains the behaviour behind it.

The `/task` step comes from the folder: `status.py` prints it on its first line (`Step: <step> - <reason> · read <file>`, and for `build` `, then /flow <file>`) and in `--json`, whose `read` and `flow` hold the two files (`STEP_FILES` and `FLOW_FILES` in `step.py`; `flow` is `null` outside `build`). The first rule that holds wins. A PR's own feature (`kind: pr`, from `flow.py new --pr-feature`) is in none of them: it holds no `build`, is no `no-pr` blocker and is never the `--next` feature, since it stays open until its PR merges; the report lists it on a `PRs` line of its own, outside `Features n/m done`.

| Step | When |
|---|---|
| `finish` | the README has `abandoned` and a repo has a `worktree` |
| `close` | the README has `abandoned` and no repo has a `worktree` |
| `decide` | a decision `open` or `proposed`, not awaiting a spike and not in the `refs` of an open pending item |
| `plan` | no `.specs/roadmap.yaml` and no `feature.yaml` (the roadmap is optional: an S feature is made without one) |
| `spike` | a spike `pending` or `failed` blocks a feature not `done` |
| `pr` | a milestone PR is due (`milestone_pr`): in roadmap order, every milestone up to one with a non-empty `mergeable_alone` is `done`, a later milestone is not, and a `done` feature of those milestones has no `pr` and names a repo without `merge: local`. The reason is `<milestone> is done and has no PR: <features>` |
| `build` | a `feature.yaml`, or a roadmap feature without one, not `done` |
| `review` | an item not `concluded` and without a `pr_note` |
| `close` | the README lists repos and none has a `worktree` (finish clears them) |
| `finish` | the README lists repos and every one has `merged` (a worktree remains) |
| `pr` | a feature without a `pr` link, unless its repo has `merge: local` and a `done` PR feature: that merge happened |
| `merge` | every feature has a PR, or a local merge whose PR feature is `done`, and a README repo has no `merged` |
| `finish` | otherwise: no README repos (a legacy header) |

`merged` is written by `task.py merged`, which asks `gh` whether each PR is `MERGED` into the repo's `target`, or, for a PR merged into another branch (a stacked PR), whether GitHub's compare API finds its merge commit in the `target` or, failing that or when the compare cannot be asked, whether its parent's squash carried it there: it merged into the head branch of another PR of the repo's features that counts as merged, by either rule, strictly before that PR merged (a stack squash-merged by hand), and for a repo none of whose features has a PR (a local merge) asks git whether its branch, or every task commit once the branch is gone, is in its `target` (default `main`); a task with its own `repo` committed to another repository and is not checked. It also writes nothing while a PR's own feature of a repo it checks is not `done` (`<feature>: PR feature is open: finish it once its PR merged`): the agent finishes that feature when its PR merges, and `merged` only holds the record until it did. The step reads only the field. A local-merge task goes from `pr` to `finish` once `merged` is recorded, or to `merge` when it stopped after finishing its PR feature and before `merged`; a task whose worktrees are already gone goes to `close` without it, and `close.py check` asks gh and git again before it closes.

`consolidate` is never the answer: the brief holds no task, and `STEP_FILES` lists its file only for `/task <slug> consolidate`, which runs it at any step.

Beside the reason, `--json` gives the step's `blockers` as data, the same entities the reason names, and `your_turn`. The reason is worded from them:

| Step | Each blocker (`id`, `kind`, `state`) |
|---|---|
| `decide` | a decision, `decision`, `open` or `proposed` |
| `plan` | `roadmap.yaml`, `roadmap`, `missing` |
| `spike` | a spike, `spike`, `pending` or `failed` |
| `build` | a feature (or a roadmap feature without a file), `feature`, its status |
| `review` | an item, `item`, its status |
| `pr` | a feature, `feature`, `no-pr` |
| `merge` | a repo, `repo`, `unmerged` |
| `finish` | a repo, `repo`, `worktree` |
| `close` | none |

Each blocker also has `waiting`: `true` when it waits on someone else, because its id is in the `refs` of an open pending item, or it is a decision `proposed` whose `discuss_with` names someone and not `me`, or it is an item where everything its requirements miss (see Status) waits by those two rules, or it is an `unmerged` repo with a feature carrying a PR (the reviewer's move). An item with nothing missing, or missing something that names no id (no root decision, no validation), does not wait.

`your_turn` says whether the next action is the user's: always on `plan`, `build`, `pr`, `finish` and `close`; on `decide`, `spike`, `review` and `merge` when some blocker is not `waiting`. A failure of the checks makes it `true` on any step.

## Next session

`status.py <task> --next` prints one line, the command that opens the next session (`next_command` in `step.py`), and exits 0; when the checks fail it prints them instead and exits 1. Off a `build` step the line is `/task <slug> <step>`. On `build` it is `/task <slug> <feature>`, the feature being the first that holds:

1. a roadmap feature, in roadmap order, whose `feature.yaml` is not `done`;
2. a `feature.yaml` with no `roadmap:` link that is not `done` (an S fix-up, a stage-reviews feature), named by its folder;
3. the first roadmap feature `flow`'s `roadmap.py` `ready()` returns, the one `flow.py roadmap` lists first under Ready to start.

With none of them it prints `/task <slug>`; the checks make that unreachable, since a `build` step has a feature not `done` and an acyclic `blocked_by` chain always ends at a ready feature. The slug is the folder name without its `YYYY-MM-DD-HHMM-` stamp.
