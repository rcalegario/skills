# resume

Runs when `/task <slug>` finds the task folder.

1. When the base text is a link (an issue, a ticket), ask whether it changed or gained comments since the last session; write what changed into `context/`, decisions or `pending.yaml`, and journal it.
2. Run `status.py`, read the last journal notes and `git -C <home> log --oneline -5 -- <task>`, then go to the step on its first line, `Step: <step> - <reason>` (`build` runs through `/flow`; `done` means the work is delivered; open pending items stay in the agenda until closed). The rules that pick it are in `<skill-dir>/docs/step.md`; the **Missing** column says what holds each requirement back. `finish` is printed once every feature has a PR link: check the PR is merged before running it.

Say in one line where the task stands and which step you are taking.
