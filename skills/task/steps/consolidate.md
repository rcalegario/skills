# consolidate

Write `brief.md` from the template, following the note under each section: **Today** from `context/`, **Target** and **Path** from the decided tree, **Open items** below its block. Cite only active decisions and items, each by what it is in a few words and its id in parentheses; restate no decision in full. When the step is `consolidate`, its reason names the groups of sources that changed since the brief was stamped (`context`, `acs`, `decisions`): reread what the brief says about them, correct it, then run `task.py consolidate` to stamp `date` and `sources`, then `task.py journal`, commit.

With `--publish`, the reader is someone outside the task: write a version without task ids (drop each id in parentheses and keep the words before it; an id with no words before it becomes what it names) and publish it the way the user picks: Claude Docs or an Artifact. Record the link with `task.py journal`.
