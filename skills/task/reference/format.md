# Task folder format

A task folder records the facts, decisions, plan and proof behind one piece of work. It lives in `<home>/tasks/<main-repo>/<YYYY-MM-DD-HHMM>-<slug>/`: the first level is the task's main repo, the name carries the start time (see `../steps/start.md`). Templates are in `../templates/`. Write in English; code, paths and names in backticks; dates `YYYY-MM-DD`; titles in YAML between quotes.

## Files

| Path | Format | Holds |
|---|---|---|
| `README.md` | md + YAML header | the base text verbatim (with its link), the problem, who it serves, what stays out. Header: `id` (the folder name), `title`, `link`, `repos:` (exactly one with `main: true`); `abandoned` and `abandoned_why` once `task.py abandon` stopped the task |
| `acs.yaml` | YAML | outcomes (`AC-n`) and extras (`X-n`), each split into requirements, each with its derived `status` |
| `context/*.md` | md + YAML header | facts only, each file with its `code` and the date it was read |
| `context/archive/` | any | frozen old material, read only, never checked |
| `decisions/D-nn-<slug>.yaml` | YAML | one question per file |
| `validations/V-nn-<slug>.yaml` | YAML | one concrete check, with evidence: a proof of a requirement, or a spike (`decides`) that settles a decision |
| `validations/evidence/` | any | logs and screenshots a validation lists in `attachments` |
| `pending.yaml` | YAML | what the task still lacks: actions with other people or tasks (`P-n`) |
| `follow-ups.yaml` | YAML | improvements for later, which the task does not need (`FU-n`); created with the first one |
| `journal.yaml` | YAML | events in date order (`J-nnn`) |
| `judge.yaml` | YAML | the judge's verdicts in date order (`JV-nnn`): `date`, `stop`, `target`, `mode`, `model` (the category's, from `autonomy.yaml`), `verdict`, `reason`, `signals`, `notes`, `user_answer` (`agree`, `disagree` or null) and `user_note` (the reason of a disagreement); written only by `task.py judge` and `task.py answer`; its text is the judge's own, so the ids it cites are not checked |
| `brief.md` | md + YAML header | optional, written on request: the task in one file as of its date (today, target, path, open items). Header: `code`, `title`, `date`, and `sources` (one hash per group of files it summarises, see Brief blocks) |
| `.specs/` | `/flow` | `roadmap.yaml` and `features/<id>/` with `spec.md` and `feature.yaml` |
| `repos/<repo>/` | git worktree | the code, on the task's branch; ignored by the home repo and by `status.py` |

## Closed folder

A closed task leaves `<home>/tasks/<main-repo>/closed/<task>/` in place of its folder, holding `files.zip`, `manifest.yaml`, `closed.md` and `follow-ups.yaml`, plus a copy of `judge.yaml` when the task has one, read by the retro of later tasks (see `../steps/close.md`). A task closes with no pending item open, so only a folder closed before that rule has a `pending.yaml`.

Where each thing goes: **fact** → context; **choice** → decision; **change to the code** → a `/flow` feature; **proof** → validation; **experiment that picks an option** → spike (a validation with `decides`); **what the task still lacks** (an action with someone else) → pending; **improvement for later**, an extra the task can end without → follow-up; **event** (something read, decided, changed) → journal. Cite a fact by what it says in a few words and its id in parentheses; never copy it.

## Chain

```text
requirement (acs.yaml) ──decision──▶ root decision ◀──born_from── child decisions
        ▲                                 ▲                              ▲
        │                                 └──── story.decisions ─────────┴── /flow feature
        └──────── proves ── validation ◀──── story.validations ──────────────────┘
```

Each link is written in one place; `status.py` derives the reverse:

| Link | Written in |
|---|---|
| requirement → root decision, validations | `acs.yaml` |
| child decision → the decision that created it | `born_from` of the decision |
| feature → decisions, validations | `story:` block of `feature.yaml` |
| roadmap feature not yet spec'd → decisions | `decisions:` of its entry in `roadmap.yaml` |
| spike → the decisions it settles | `decides` of the validation |
| pending item, journal note → ids it touches | `refs` |

## Ids

| Id | What | Born in |
|---|---|---|
| `AC-n` | an outcome that makes the task done: an acceptance criterion of the base text, or one settled at start | `acs.yaml` |
| `N-n` | a note item of an Aha story, an item like `AC-n` (`extensions/aha/aha.md`) | `acs.yaml` |
| `X-n` | item beyond the base text (nice to have), so scope growth stays visible | `acs.yaml` |
| `AC-n.m`, `X-n.m` | requirement inside an item | `acs.yaml` |
| `D-nn`, `V-nn`, `P-n`, `FU-n`, `J-nnn`, `JV-nnn` | decision, validation, pending item, follow-up, journal note, judge verdict | their files |
| `<CODE>-n`, `<CODE>-n.m` | section of a context file or of `brief.md` | the heading itself |

- Each context file declares an upper-case `code` in its header, and each heading carries the id: `## NOW-7 Firewall today`, `### NOW-7.2 Docker bypasses ufw`.
- Ids are permanent: a new item takes the next free number; existing ones never move, even when the order looks odd.
- Cite in plain text, the words that say what the thing is first and the id in parentheses: `the PR lock (D-12)`, `Docker bypasses ufw (NOW-7.2)`, so the reader need not look it up. `status.py` fails on a cited id that does not exist, in any file.
- `brief.md` cites only what holds on its date: `task.py consolidate` refuses one that cites an id that does not exist, a `superseded` decision (naming the active end of its `superseded_by` chain), a `dropped` decision, a `dropped` item or a requirement of one. Other files may cite them as history; the brief says it in words. After that date nothing in it fails the checks.

## Requirements and the decision tree

- A requirement is one verifiable thing an item asks for, and points to **one** root decision. A decision may be the root of several requirements.
- A new question: **is it in the text of the AC?** It becomes a requirement. **Does it exist only because of a choice of ours?** It becomes a child decision, with `born_from` naming the decision that created it.
- `born_from` is strict: "this question exists because of that choice". Influence goes in the text.
- A context fact that threatens a decision becomes a child decision of it, not a new requirement. When the base text did not foresee the fact, say so in `consequences`.
- A requirement's tree is its root plus every active child, recursively. `superseded` and `dropped` decisions leave the tree. Every active decision sits in some tree; anything beyond the base text goes into an `X-n` item.
- An item's optional `comment` says how the request was read, when there was no real alternative to that reading; when there was one, it is a decision. The judge reads both.
- The split of each item into requirements is confirmed with the user before it is written.

## Status

Every entity with a status shows it in its own file. Nobody types a status: a script writes it, and a script that sets the status of a higher entity first checks the lower ones. The machine of each entity is in the table below; which are derived and how the scripts check them is in `../docs/status.md`.

`acs.yaml` (requirements, items) and `roadmap.yaml` (features, milestones) get theirs from `task.py <task> sync`, which every `task.py` command also runs. After a `/flow` command in a task (a task `verifying`, a check `pass`), run `task.py <task> sync`, so the requirements follow the features.

By hand stay the prose and structure the scripts cannot know: `README.md`, `acs.yaml` (the split into requirements, confirmed with the user), `context/`, the free text of options, consequences and open points inside a decision, and the prose of `brief.md` when there is one. Edit them, then run `status.py`.

| Entity | File | Machine | Moved by |
|---|---|---|---|
| decision | `decisions/D-nn-*.yaml` | `open` (no option chosen) → `proposed` (option recommended, awaiting confirmation) → `decided`; `decided`, `proposed` → `superseded` (with `superseded_by`); `dropped` (the question no longer exists) | `task.py decide`, `supersede` (a decided decision is never decided again: supersede it), `drop` |
| validation | `validations/V-nn-*.yaml` | `pending` → `passed` \| `failed` (rerun allowed) \| `dropped` (final) | `task.py validate` |
| pending item | `pending.yaml` | `open` → `done` \| `dropped` (both final) | `task.py close`, `task.py defer`; in a closed folder, `close.py --close-item` |
| follow-up | `follow-ups.yaml` | `open` → `done` \| `dropped` (both final) | `task.py close`; in a closed folder, `close.py --close-item` |
| requirement | `acs.yaml` | `discovery` → `deciding` → `decided` → `built` → `concluded` (it can move back) | `task.py sync` |
| item | `acs.yaml` | the lowest status of its requirements, or `dropped` (an `X-n` the user dropped, written by hand) | `task.py sync` |

Features, their tasks and checks, and the roadmap change status only through the `flow.py` commands in the `flow` skill's `SKILL.md`.

A requirement's status and what it still misses are printed by `status.py` (its **Open** lines, or the **Missing** column with `--all`); the rules are in `../docs/status.md`.

## Brief blocks

The brief is a snapshot: no step waits on it, and only `task.py consolidate` writes it. The command stamps `date` and `sources` in its header, and `status.py` gives one warning once the sources change after that date. BRIEF-2 and BRIEF-4 each start with a block the command writes between `task:generated` markers: nothing between the markers is edited by hand, and hand prose goes below the block. How the hashes and blocks are built is in `../docs/brief.md`.

## Decisions

- Required: `title`, `question`; `decision` once decided or superseded; `why` once decided. Other keys are optional: `task.py` writes `context`, `born_from` and `discuss_with` empty, and an empty key may stay empty.
- Each option has `status`: `chosen`, `recommended`, `alternative` or `dropped`, plus `how`, `pros`, `cons`.
- When a decision changes course, write a new one with `supersedes`, and set the old one `superseded` with `superseded_by`. The old file stays.
- A finding that is not a choice becomes a context fact, and the decision becomes `dropped`.
- `discuss_with` names who must confirm: a person, a team, another task's slug, or `me` for a self-check. The agenda in `status.py` groups by it.
- `needs_code: false` marks a decision that changes no code (e.g. "keep production behaviour").
- `pr_note` holds the text the PR must carry because of this decision, in English and ready to paste. It disappears from the PR when the decision leaves the tree.
- A decision that only an experiment can settle gets a spike (see Spikes). It stays `open` or `proposed` (the working hypothesis) until the spike `passed`; `status.py` fails a `decided` decision whose spike has not passed. Its `why` then cites the spike and its evidence.

## Validations

Status `pending` → `passed` or `failed`, with `date` and `evidence`; or `dropped` when what it proved left the task. Every requirement has at least one validation; a validation may prove several. `depends_on` names features or other tasks it waits for.

### Spikes

A spike is a validation with `decides: [D-nn]`: an experiment, usually on a real environment, that picks between the options of a decision before any code is written for it.

- It proves no requirement: it never appears in `acs.yaml`, and a requirement still needs a validation of the delivered code.
- `passed` means it answered the question (the answer goes into the decision); `failed` means it was inconclusive and blocks like `pending`. `dropped` when the question went away.
- It blocks the features that link its decisions, not the roadmap: `status.py --gate spec --feature F` fails while a decision of `F` (its roadmap `decisions:` or its `story.decisions`) waits for a spike. The roadmap may be approved with the spike still pending.
- `status.py` lists every spike not passed under **Spikes**, with the features it blocks, and marks its decisions in the agenda.

## Pending

One entry per action with someone else, with `id`, `with`, `action`, `refs`, `status`, `closed` and `link`. `with` names who; `action` what must happen; `refs` the ids behind it. Closing sets `status: done` (or `dropped`) and `closed`. An open one holds the close. A comment posted on an issue or ticket records its link in `link`. One the task can end without is an improvement for later: `task.py defer` turns it into a follow-up and drops it with `deferred_to: FU-n`.

## Follow-ups

One entry per improvement for later, with `id`, `text`, `refs`, `status` and `closed`, plus `link` when closed with one. It never holds the step, a gate or the close check, and `status.py` lists the open ones apart from the Agenda. When the task cannot end without it, it is a pending item, a decision or a requirement instead.

## Journal

Every relevant change adds a note at the end (`task.py journal` picks the next `J-nnn` and the date): code read, decision created or changed, validation run, pending posted, reorganization. Old notes stay as written; a fix is a new note with `type: correction`. A note has `id`, `date`, `type`, `text`, `refs` and `session`, the Claude Code session that wrote it, left out outside Claude Code.

`--type` takes one of a closed set, and `task.py` refuses any other:

| Type | For |
|---|---|
| `start`, `decision`, `consolidate`, `plan`, `spike`, `spec`, `build`, `validation`, `review`, `outbound`, `pr`, `merge`, `finish`, `abandon`, `correction` | the step or event of that name; these make the timeline of `closed.md` |
| `note` | any other event: code read, progress, a finding, a reorganization; left out of the timeline |

## Repos

Each entry of `repos:` in the README header names a repo the work changes:

```yaml
repos:
  - name: ponto-api
    origin: ~/projects/ponto-api           # the main checkout
    worktree: repos/ponto-api              # relative to the task folder; null when none
    branch: feat/ponto-export-csv
    target: main                           # the branch it merges into; main when left out
    merge: local                           # only for a repo that takes no PR; left out otherwise
    merged: 2026-11-20                     # written by task.py merged, never typed
```

`merge: local` marks a repo whose work merges into its `target` on this machine, with no PR. Such a repo gets no PR when a milestone ends: its branch merges once, at the end (`steps/pr.md`).

A `/flow` feature names its repo in `repo:`, and its `flow.py --root` is that repo's worktree (or `origin` when `worktree` is null).
