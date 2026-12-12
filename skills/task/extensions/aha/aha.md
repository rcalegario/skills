# Aha extension

Read when `/task <id>` names an Aha record (`SKILL.md`, Extensions). Follow `SKILL.md` and the step files as written; this file adds to a step or replaces part of it, under the same step name (`steps/<step>.md`). Nothing here applies to a task that is not an Aha story.

Tools: `read_records` (Aha MCP). `<AHA-ID>` is the record id (`AHSMT-85-2`); the task slug is that id in lowercase (`ahsmt-85-2`), so the folder is `<home>/tasks/<main-repo>/<YYYY-MM-DD-HHMM>-ahsmt-85-2/`.

## start

- **Read the base** (replaces the base-text question and the grilling): `read_records` the story (`fields: detailed`, include `comment`), then its parent feature with its `requirement` association, to know the sibling stories. Read every comment: they carry what the description lacks. Grill only the gaps the story leaves.
- **Branch**: `<type>/<AHA-ID>-<slug>` when the repo documents none, e.g. `feat/AHSMT-72-16-promote-final-without-rebuild`; without an Aha record (a dependency bump) `<type>/<slug>`.
- **Folder**: use `README.aha.md` instead of the base `README.md` template. Fill `comments_read_until` with the newest comment's timestamp.
- **Items**: besides the story's `AC-n`, split each item of the story's Note into `N-n`, and write each `N-n` in `acs.yaml` like an `AC-n`. A `N-n` has requirements and a root decision as any item does.

## Resume

Replaces step 1 of `steps/resume.md`. Before running `status.py`: read the story's comments newer than `comments_read_until`. Write what they change into `context/`, decisions or `pending.yaml`, journal it, and move the marker.

## consolidate --publish

Also offer a comment on the story with the version without ids (**outbound** format), and record its link with `task.py journal`; when it waits on an answer, open a pending item with the PO and close it with `close P-n --link`.

## pr

Used only for the topics the repo leaves undocumented, on top of `fallback/`:

- **Title**: `<type>(<scope>): [AHSMT-x-y] <summary>`; leave the bracket out when there is no record.
- **Body**: under Related Work add `**Aha record:** [AHSMT-x-y](https://komatsuahs.aha.io/requirements/AHSMT-x-y)`, the most specific record (the requirement, otherwise the feature `https://komatsuahs.aha.io/features/AHSMT-x`). Only bot, dependency or hotfix PRs write `N/A — <reason>`. Author checklist: title and branch carry the id, the record is linked. Reviewer checklist: the linked record matches the change.
- After the PR is open, do not offer a comment with its link (replaces that part of step 4 of `steps/pr.md`): the PR links to the story by itself through the id in its title and branch.

## finish

Before the worktree cleanup, offer a comment on the story that closes it for the PO and the team, as an **outbound** stop that names no judge category: the user answers it in every mode, as their check of the task's conclusion. Write it in the story's language, without task ids (`D-nn`, `V-nn`, `N-n`) and with no PR link, since the PR links to the story by itself through the id in its title and branch:

- **How each AC was met**: one line per `AC-n` and `N-n` of the story, named by its text, saying what in the delivered change meets it and how it was proven (from its requirements, decisions and passed validations).
- **What had to change**: each item that could not be met as written, with why and what was done instead: a requirement read differently (its `comment`), an item left open (its `pr_note`), a dropped item or a decision that narrowed the scope. Say so plainly when nothing changed.

Once posted, record its link with `task.py journal`.
