# resume

Runs when `/task <slug>` finds the task folder.

1. When the base text is a link (an issue, a ticket), ask whether it changed or gained comments since the last session; write what changed into `context/`, decisions or `pending.yaml`, and journal it.
2. Run `status.py <target> --text "<the words after the target>"` (`--text ""` when there are none). Its first line names the step and its file: `Step: <step> - <reason> · read <file>` (for `build`, then the `/flow` file it adds). The `Route:` line says where the words go: follow it by the Free text table of `SKILL.md`. The **Open** lines say what holds each open requirement back; `--find <id>` locates a cut agenda entry.
3. For each feature `pr:` that is `OPEN` (`gh pr view <url> --json state`), read the PR as `feedback.md` step 2 does. An unresolved thread, a base `BEHIND` or `DIRTY` or a failing check sends the session to `steps/feedback.md` before the Step. With none of them, say the PR waits on its reviewer. The watch of the session that opened the PR ended with that session. This session watches the PR only once it runs a round there.
4. **At Step `close`**, go on only when the Route is `step close`: close removes the task folder, so only the user's ask starts it. On any other Route, `continue` included, handle the words of a `question` or `item` route first, then say the task is ready to close, print `/task <slug> close` and stop.

Say in one line where the task stands and which route you are taking.
