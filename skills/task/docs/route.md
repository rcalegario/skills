# Route

For maintainers: what the `task` scripts do on their own. Agents follow `../SKILL.md` (Free text); this file explains the behaviour behind it.

`status.py <target> --text TEXT` routes the words after the target with `route.py` (`route`), which reads no file. Without `--text` nothing is routed. `--text` writes nothing and keeps the exit code.

The first rule that fires wins:

| Order | Signal | Route | Next |
|---|---|---|---|
| 1 | the first word is a `/task` command (`commands()` in `status.py`: `STEP_FILES`, `abandon`, `feedback`, `status`) | `step <name>` | that step's file (`follow the Step line` for `status`) |
| 2 | feedback words (`is_feedback`), with a `PR_REF` or without a `QUESTION` cue | `feedback` | `read steps/feedback.md` |
| 3 | `CONTINUE` words, or no text | `continue` | the Step line's file |
| 4 | a `QUESTION` cue: `?`, or a leading question word | `question` | `answer by the SKILL.md table` |
| 5 | an item id the task defines | `item <ID>` | the Step line's file |
| 6 | none | `none` | `route by the SKILL.md table` |

Feedback words are `PR_WORDS` (comments, Copilot, CI, rebase, conflicts), or `GENERIC_FEEDBACK` (fail, check, review, base: as common in task talk as on a PR) next to a `PR_REF`. A command word followed by feedback words and a `PR_REF` routes to `feedback`, not to the step ("review comments on PR 42"); with no feedback words after it ("review PR 42") it stays the step.

The word lists are the regular expressions at the top of `route.py`, in Portuguese and English. Continue words come before the question cue, so "onde paramos?" continues.

`ids_in` reads the ids in the text and writes them as the task does (`p2` is `P-2`, `fu2` is `FU-2`, `f2.1` is `F2.1`); an id counts only when `status.py --find` finds it. The first one sets the `Focus: <kind> <ID>` line when the target set no focus (`KINDS` maps the prefix to the kind), so a question naming an item keeps the item in view without becoming work on it.

The line is `Route: <route> - <why> · <next>`, after the Step, Task and Focus lines; `--json` adds `route: {route, why, read}`, `read` being `null` when the next move is the table.

The rules were measured on labelled `/task` openings of real sessions; change a word list against such a measure, not by feel.
