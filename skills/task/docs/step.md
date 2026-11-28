# Step

For maintainers: what the `task` scripts do on their own. Agents follow `../reference/format.md`; this file explains the behaviour behind it.

The `/task` step comes from the folder: `status.py` prints it on its first line (`Step: <step> - <reason>`) and in `--json`. The first rule that holds wins:

| Step | When |
|---|---|
| `decide` | a decision `open` or `proposed`, not awaiting a spike and not in the `refs` of an open pending item |
| `consolidate` | no `brief.md`, no `date` or `sources` map in it, or a group of sources whose hash differs from the one stamped in it |
| `plan` | no `.specs/roadmap.yaml` |
| `spike` | a spike `pending` or `failed` blocks a feature not `done` |
| `build` | a `feature.yaml`, or a roadmap feature without one, not `done` |
| `review` | an item not `concluded` and without a `pr_note` |
| `done` | the README lists repos and none has a `worktree` (finish clears them) |
| `pr` | a feature without a `pr` link |
| `finish` | otherwise: every feature has a PR and a worktree remains |

Whether a PR is merged is not read: check it before `finish`.

Beside the reason, `--json` gives the step's `blockers` as data, the same entities the reason names, and `your_turn`. The reason is worded from them:

| Step | Each blocker (`id`, `kind`, `state`) |
|---|---|
| `decide` | a decision, `decision`, `open` or `proposed` |
| `consolidate` | `brief.md`, `brief`, `missing`, `no-date` or `no-sources`; or each changed group, `source`, `changed` |
| `plan` | `roadmap.yaml`, `roadmap`, `missing` |
| `spike` | a spike, `spike`, `pending` or `failed` |
| `build` | a feature (or a roadmap feature without a file), `feature`, its status |
| `review` | an item, `item`, its status |
| `pr` | a feature, `feature`, `no-pr` |
| `finish` | a repo, `repo`, `worktree` |
| `done` | none |

Each blocker also has `waiting`: `true` when it waits on someone else, because its id is in the `refs` of an open pending item, or it is a decision `proposed` whose `discuss_with` names someone and not `me`, or it is an item where everything its requirements miss (see Status) waits by those two rules. An item with nothing missing, or missing something that names no id (no root decision, no validation), does not wait.

`your_turn` says whether the next action is the user's: always on `consolidate`, `plan`, `build`, `pr` and `finish`; on `decide`, `spike` and `review` when some blocker is not `waiting`; never on `done`. A failure of the checks makes it `true` on any step.
