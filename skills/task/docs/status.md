# Status

For maintainers: what the `task` scripts do on their own. Agents follow `../reference/format.md`; this file explains the behaviour behind it.

Every entity with a status shows it in its own file. Two kinds:

- **Derived** (requirement, item, roadmap feature and milestone): the status follows from the entities below it. It is written by `task.py sync` (which every `task.py` command runs after its own edit) or by `flow.py`; `status.py` fails when the written status differs from the computed one, and when it is missing. A feature and its tasks also follow what lies below them, but `flow.py` moves them through its own commands and `status.py` does not check them.
- **Recorded** (decision, validation, pending item, follow-up, check): a person's act changes it, through the `task.py` or `flow.py` command that owns it, which refuses a move the machine does not allow.

## Requirement status

| Status | When |
|---|---|
| `discovery` | no decision, more than one, or no validation |
| `deciding` | some decision in the tree is not `decided` |
| `decided` | tree all `decided`; some decision with `needs_code` (default true) has no `/flow` feature, or one not `done` |
| `built` | every needed feature `done`; some validation has not `passed` |
| `concluded` | every validation of the requirement `passed` |

What each requirement still misses follows its status: `discovery` the missing root decision or validation; `deciding` each decision of its tree not `decided` (with `discuss_with` and the spikes it awaits); `decided` each decision needing code with no feature, and each linked feature not `done`; `built` each validation not `passed`. `status.py` prints it on its **Open** lines, one per group of requirements sharing status and what they miss, with every concluded section reduced to a count on one summary line; `--all` prints every row with the **Missing** column; `--json` carries it too. Warnings sharing the text after their first `: ` print as one line with their prefixes joined, one per warning with `--all`.

## Judge verdicts

`judge.yaml` has no status: `task.py judge` appends each verdict, and `checks.py` (`check_verdicts`) fails an entry with no or a duplicated `id`, no `date`, a `stop`, `mode` or `user_answer` outside `verdict.py`'s lists, a `model` outside `autonomy.py`'s, a `disagree` with no `user_note`, or a verdict, reason, signals or notes that break the rubric's rules (`verdict.problems`, the same rules `task.py judge` refuses an answer by). Its `JV-nnn` ids are defined ids that any file may cite; the text inside `judge.yaml` is the judge's own, so `check_references` skips it, like `brief.md` (`UNCHECKED`). A feature whose `approved.by` names the judge for any step needs a `pass` or `pass-with-notes` verdict with stop `spec` whose `target` is the feature's name or its roadmap id (`check_judge_approvals`).

## Pending items and follow-ups

`checks.py` (`closable`) holds the rules `pending.yaml` and `follow-ups.yaml` share: an entry with no or a duplicated `id`, a status outside `open`, `done` and `dropped`, or an ended one with no `closed` fails. A pending item also needs `with` and `action`, a follow-up its `text`. `task.py close` finds the file by the id's prefix (`commands.ITEM_FILE`, also used by `close.py --close-item`). `task.py defer` refuses an item that is not an open `P-n` before it writes, then appends the follow-up with the item's `action` and `refs`, and ends the item as `dropped` with `deferred_to`.

An open follow-up holds nothing: `step.py`, `gates.py` and `close.py check` never read `follow-ups.yaml`. The report lists the open ones under **Follow-ups**, after the Agenda and never in it, and `--json` carries them in `follow_ups`.

## Folder layout

`checks.py` (`check_layout`) fails a folder not named `YYYY-MM-DD-HHMM-<slug>`, a README with more than one `main: true`, and a folder whose parent is not the main repo. A README with no `main` is the old layout (`tasks/<slug>/`): it only warns, so old tasks keep working.
