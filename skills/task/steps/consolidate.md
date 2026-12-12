# consolidate

Runs only on request, at any step: no step waits on the brief. It is a snapshot for people, the task in one file as of its date.

1. Write `brief.md` from the template, following the note under each section: **Today** from `context/`, **Target** and **Path** from the decided tree, **Open items** below its block. Cite only active decisions and items, each by what it is in a few words and its id in parentheses; restate no decision in full. When a brief already exists, the warning of `status.py` names its date and the groups of sources that changed since (`context`, `acs`, `decisions`): reread what it says about them and correct it.
2. Run `task.py <task> consolidate`, which writes the generated blocks and stamps `date` and `sources`. On an `ERROR` nothing was written: fix what it lists and run it again.
3. `task.py journal`, commit.

With `--publish`, the reader is someone outside the task: write a version without task ids (drop each id in parentheses and keep the words before it; an id with no words before it becomes what it names) and publish it the way the user picks: Claude Docs or an Artifact. Record the link with `task.py journal`.
