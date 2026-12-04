# resume

Runs when `/task <slug>` finds the task folder.

1. When the base text is a link (an issue, a ticket), ask whether it changed or gained comments since the last session; write what changed into `context/`, decisions or `pending.yaml`, and journal it.
2. Run `status.py <target> --text "<the words after the target>"` (`--text ""` when there are none). Its first line names the step and its file: `Step: <step> - <reason> · read <file>` (for `build`, then the `/flow` file it adds). The `Route:` line says where the words go: follow it by the Free text table of `SKILL.md`. The **Open** lines say what holds each open requirement back; `--find <id>` locates a cut agenda entry.

Say in one line where the task stands and which route you are taking.
