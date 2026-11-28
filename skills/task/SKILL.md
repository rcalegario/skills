---
name: task
description: Drive a piece of work from its acceptance criteria to a draft PR, with decisions in rounds, a brief, a /flow roadmap and review, all kept in a versioned task folder. /task <slug> [decide|consolidate|plan|spike|review|pr|finish|status]
disable-model-invocation: true
---

# task

```
start ──► decide ──► consolidate ──► plan (/flow) ──► build (/flow) ──► review ──► pr ──► finish
            ▲______________ decide is open at every step _____________________________|
                                                 └─ spike: runs before the SPEC of a feature whose decision waits on it
```

`<skill-dir>` is the folder holding this file. The task folder format (files, ids, the decision tree, status rules) is in `<skill-dir>/reference/format.md`: read it before the first write in a session. Templates are in `<skill-dir>/templates/`. Never type a `D-`, `V-`, `P-` or `J-` id, a date or a status into a YAML by hand (`AC-n` and context codes are chosen by hand): `python3 <skill-dir>/scripts/task.py <task> <command>` (needs PyYAML) writes them and runs the `status.py` checks after each change (exit 1 on a failure). `python3 <skill-dir>/scripts/status.py <task>` reads and checks; `--find <id>` prints where an id is defined.

Write every file in English. Talk to the user in the language they use.

The `.md` files (context, `brief.md`, the specs) are for the user to read: where a shape, a flow or a change is the point, show it with the visuals in `~/.claude/skills/flow/reference/visuals.md` (call tree, file tree, `diff`, Mermaid) instead of describing it.

## Steps

`/task <slug>` starts the task, or resumes it at the step its state shows; `/task <slug> <command>` runs a step by name. Before acting on a step, read its file; in an Aha task, also the extension's section of the same name.

| Step | Read | Command: does |
|---|---|---|
| `start` | `steps/start.md` | `/task <slug>` with no folder: create the task |
| `resume` | `steps/resume.md` | `/task <slug>` with a folder: go to its step |
| `decide` | `steps/decide.md` | `decide [topic]`: a round of decisions, at any step |
| `consolidate` | `steps/consolidate.md` | `consolidate [--publish]`: write `brief.md`; `--publish` also shares it as a page |
| `plan` | `steps/plan.md` | `plan`: the roadmap and the first feature with `/flow` |
| `build` | `steps/plan.md` | each feature with `/flow` BUILD (its `steps/build.md`) |
| `spike` | `steps/spike.md` | `spike [V-nn]`: run a spike, settle the decision it names |
| `review` | `steps/review.md` | `review`: close the story's checks and the `/flow` review |
| `pr` | `steps/pr.md` | `pr`: compose and open the draft PR |
| `finish` | `steps/finish.md` | `finish`: after the merge, remove the worktrees and local branches |
| `status` | - | `status`: print `status.py` and say what step comes next |

## Writing the files

| To | Run |
|---|---|
| add a journal note | `task.py <task> journal --type T --text X [--refs D-01,V-02]` |
| ask a decision | `task.py <task> new decision <slug> --title T --question Q [--born-from D-01] [--requirement AC-1.1,AC-2.1] [--discuss-with who]` (with neither, `status.py` fails it as an orphan) |
| record an answer | `task.py <task> decide D-nn --decision X --why Y [--proposed] [--pr-note N]` |
| change course | `task.py <task> new decision ...`, then `task.py <task> supersede D-old D-new` |
| drop a decision whose question no longer exists | `task.py <task> drop D-nn --why W` (refused while it has active children) |
| write a validation or spike | `task.py <task> new validation <slug> --title T --how H --expected E [--where W] [--requirement AC-1.1,AC-2.1 \| --decides D-nn]` (a spike proves no requirement) |
| record a run | `task.py <task> validate V-nn --status passed\|failed\|dropped --evidence E [--attach file]` |
| open or close a pending item | `task.py <task> new pending --with who --action A [--refs ...]`, `task.py <task> close P-n [--status done\|dropped] [--link URL]` |
| stamp the brief | `task.py <task> consolidate` |
| write the statuses of requirements, items and the roadmap, and the open items of the brief | `task.py <task> sync` |

Statuses are never typed, and what stays hand-written is listed in `format.md`, Status.

## Home and task folder

`<skill-dir>/config.yaml` holds `home`, the central folder. When it is missing, ask for it and write it. The home is one git repository with its own `CLAUDE.md`; read it at the start of a session. When the home does not exist yet, `start` creates it.

Every task lives in `<home>/tasks/<main-repo>/<YYYY-MM-DD-HHMM>-<slug>/` (`tasks/ponto-api/2026-11-15-1430-export-csv/`), written `<task>` below. `/task <slug>` finds its folder with `ls -d <home>/tasks/*/*-<slug>`.

## Extensions

An extension holds the rules of one kind of source, in `<skill-dir>/extensions/<name>/`. This file only recognises when to use it:

- **Aha**: `/task <id>` where the id looks like `<PREFIX>-<n>` or `<PREFIX>-<n>-<m>` (`AHSMT-85-2`) and `read_records` finds it. Read `<skill-dir>/extensions/aha/aha.md` before the first step and follow it together with this file, step by step. Any other id is a plain task.

## Ground rules

- **Facts are looked up, decisions are asked, unknowns are spiked.** Read the code, the base text and the docs yourself (sub-agents for broad reads) and write what you learn into `context/`. Put to the user only the choices that are theirs. When neither the facts nor the user can pick an option without trying it, propose a spike.
- **From the home, read each repo's `AGENTS.md` / `CLAUDE.md` yourself**: they are not loaded up front from there, and the repo's `.claude/` settings and hooks do not apply.
- **Outbound needs a yes.** Any write to an issue or ticket (a comment, a field, a status), a push, a PR and removing a worktree each wait for the user to approve the exact action in this conversation (**outbound** format).
- **One approval format.** Every stop that waits for the user's yes uses the skeleton and the type named at that stop, from `~/.claude/skills/flow/reference/approvals.md`.
- **Ids stay in the task folder.** Code, code comments, commits and the PR body explain the reason in words, without `D-nn`, `NOW-n` or other task ids.
- **Project conventions first.** Commits, branch names, the PR title and the PR body follow what the repo documents (`CONTRIBUTING.md`, its `AGENTS.md` / `CLAUDE.md`, a PR template under `.github/` or `docs/`). For each topic the repo leaves undocumented, use `<skill-dir>/fallback/contributing.md`, and `<skill-dir>/fallback/pull_request_template.md` when it has no PR template. Say in one line which fallback you used.
- **Every change is versioned.** After each change: `task.py journal` (each `task.py` command already runs the `status.py` checks; after a hand edit run `status.py`), then commit the task folder in the home repo (`git -C <home> add <task> && git -C <home> commit`) with a conventional title naming the task and the ids (`docs(ponto-export-csv): decide D-07 PR lock`).
