---
name: task
description: Drive a piece of work from its acceptance criteria to a draft PR, with decisions in rounds, a /flow roadmap and review, and a brief on request, all kept in a versioned task folder. /task <slug> [decide|consolidate|plan|spike|review|pr|feedback|finish|close|status]
disable-model-invocation: true
---

# task

```
start ──► decide ──► plan (/flow) ──► build (/flow) ──► review ──► pr ──► merge ──► finish ──► close
            ▲______________ decide is open at every step _____________________________|
                                                 └─ spike: runs before the SPEC of a feature whose decision waits on it
```

`<skill-dir>` is the folder holding this file. The task folder format (files, ids, the decision tree, status rules) is in `<skill-dir>/reference/format.md`: read it before the first write in a session. Templates are in `<skill-dir>/templates/`. Never type a `D-`, `V-`, `P-` or `J-` id, a date or a status into a YAML by hand (`AC-n` and context codes are chosen by hand): `python3 <skill-dir>/scripts/task.py <task> <command>` (needs PyYAML) writes them and runs the `status.py` checks after each change (exit 1 on a failure). `python3 <skill-dir>/scripts/status.py <task>` reads and checks; `--find <id>` prints where an id is defined. `status.py <task> --next` prints only the command that opens the next session: `/task <slug> <F-id>` for the feature a `build` step starts on, `/task <slug> <step>` on any other step.

Write every file in English. Talk to the user in the language they use.

The `.md` files (context, `brief.md`, the specs) are for the user to read: where a shape, a flow or a change is the point, show it with the visuals in `~/.claude/skills/flow/reference/visuals.md` (call tree, file tree, `diff`, Mermaid) instead of describing it.

## Steps

`/task <slug>` starts the task, or resumes it at the step its state shows; `/task <slug> <command>` runs a step by name. Before acting on a step, read its file (`status.py` names it on the `Step` line); in an Aha task, also the extension's section of the same name.

| Step | Read | Command: does |
|---|---|---|
| `start` | `steps/start.md` | `/task <slug>` with no folder: create the task |
| `resume` | `steps/resume.md` | `/task <slug>` with a folder: go to its step |
| `decide` | `steps/decide.md` | `decide [topic]`: a round of decisions, at any step |
| `consolidate` | `steps/consolidate.md` | `consolidate [--publish]`: on request, at any step, write `brief.md`, the task in one file as of that day; `--publish` also shares it as a page |
| `plan` | `steps/plan.md` | `plan`: the roadmap with `/flow`; ends with the first feature's command |
| `build` | `steps/plan.md` | each feature with `/flow` BUILD (its `steps/build.md`) |
| `spike` | `steps/spike.md` | `spike [V-nn]`: run a spike, settle the decision it names |
| `review` | `steps/review.md` | `review`: close the story's checks and the `/flow` review |
| `pr` | `steps/pr.md` | `pr`: compose the PR, run its independent review in the PR's own feature, then open the draft PR or merge |
| `feedback` | `steps/feedback.md` | `feedback`: a round on an open PR's comments, base and CI, at any step after `pr` |
| `merge` | `steps/finish.md` | `merge`: wait for the PR's merge, or merge the branch into its target; then `task.py merged` |
| `finish` | `steps/finish.md` | `finish`: after the merge, remove the worktrees and local branches |
| `abandon` | `steps/finish.md` | `abandon`: stop the task without merging; then `finish` and `close` |
| `close` | `steps/close.md` | `close`: once no worktree is left, check that nothing is open, then close the task |
| `status` | - | `status`: print `status.py` (what is open; `--all` for every row) and say what step comes next |

## Writing the files

| To | Run |
|---|---|
| add a journal note | `task.py <task> journal --type T --text X [--refs D-01,V-02]` (types in `format.md`, Journal) |
| add the journal note in the same call as another command | `task.py <task> <command> ... --note X [--note-type T] [--note-refs D-01,V-02]` (every command but `journal`; the type follows the command: `decision`, `validation`, `spike`, `consolidate`, `merge`, else `note`) |
| commit the task folder in the same call | `task.py <task> <command> ... --commit [--message M]` (every command, `journal` included; only once the check passes; the task folder alone, titled `docs(<slug>): <command> <ids>`, or the note's text for `journal`) |
| record the judge's verdict on a stop | `task.py <task> judge --stop C --target T --answer-file F` (`F` a file holding the judge's whole reply, or `--answer TEXT`; its last `judge:` block becomes the next `JV-nnn` of `judge.yaml`, with the category's mode and model from `autonomy.yaml`; the line printed ends with who answers the stop; exit 1 on a malformed one, and the stop goes to the user, see `judge/call.md`) |
| record the user's answer to a verdict they saw | `task.py <task> answer JV-nnn --agree \| --disagree --why R` (writes `user_answer`, and `user_note` on a disagreement; a later answer replaces it) |
| show or flip who answers a judge category's stops | `task.py <task> autonomy [--stop C --mode shadow\|auto \| --model opus\|sonnet\|haiku]` (each category's mode and model, from `autonomy.yaml`, or `autonomy.example.yaml` until a first change copies it) |
| ask a decision | `task.py <task> new decision <slug> --title T --question Q [--born-from D-01] [--requirement AC-1.1,AC-2.1] [--discuss-with who]` (with neither, `status.py` fails it as an orphan) |
| record an answer | `task.py <task> decide D-nn --decision X --why Y [--proposed] [--pr-note N]` |
| change course | `task.py <task> new decision ...`, then `task.py <task> supersede D-old D-new` |
| drop a decision whose question no longer exists | `task.py <task> drop D-nn --why W` (refused while it has active children) |
| write a validation or spike | `task.py <task> new validation <slug> --title T --how H --expected E [--where W] [--requirement AC-1.1,AC-2.1 \| --decides D-nn]` (a spike proves no requirement) |
| record a run | `task.py <task> validate V-nn --status passed\|failed\|dropped --evidence E [--attach file]` |
| open or close a pending item | `task.py <task> new pending --with who --action A [--refs ...]`, `task.py <task> close P-n [--status done\|dropped] [--link URL]` |
| record or end a follow-up, an improvement for later that the task does not need | `task.py <task> new follow-up --text T [--refs ...]`, `task.py <task> close FU-n [--status done\|dropped] [--link URL]` (in `follow-ups.yaml`, created with the first one; it never holds the task) |
| turn an open pending item the task can end without into a follow-up | `task.py <task> defer P-n` (a new `FU-n` takes its action and refs; the `P-n` is dropped with `deferred_to: FU-n`) |
| write the blocks of the brief and stamp its date and sources | `task.py <task> consolidate` (the only command that changes `brief.md`; exit 1 and nothing written when a block has no place or the brief cites an id that no longer holds) |
| record that every PR or local branch reached its target | `task.py <task> merged` (writes nothing and lists what is not merged yet) |
| watch open PRs from a Monitor, one line per new comment, failing check or moved base | `watch.py <task> [--pr URL]... [--interval S] [--state FILE]` (every feature `pr:` without `--pr`, every 300 s by default; `--state` keeps each PR's baseline across runs; exits 0 once each PR is merged or closed; started by `steps/feedback.md`) |
| stop the task without merging, after the user's yes | `task.py <task> abandon --why W` (writes `abandoned` and `abandoned_why` in the README header and drops every open or proposed decision and every pending or failed validation with W) |
| write the statuses of requirements, items and the roadmap | `task.py <task> sync` |
| list what still keeps a finished task from closing | `close.py <task> check` (exit 1 with one `OPEN:` line each) |
| show how often the owner agreed with the judge, per category, in this task and every task of the home, the mode flip each category earns and this task's disagreements | `close.py <task> retro` (writes nothing) |
| show the ignored files a close would archive, their duplicates and what dedup saves | `close.py <task> preview [--exclude G]...` (writes nothing) |
| archive them once per content, after the user's yes to the preview | `close.py <task> archive [--exclude G]...` (same globs; writes `closed/<task>/files.zip` and `manifest.yaml`) |
| write the closing record, after the archive, on a committed task folder | `close.py <task> write` (writes `closed/<task>/closed.md` with `TODO` under Summary and Lessons for you to fill, and `follow-ups.yaml` with the open `FU-n`, ids unchanged; refuses while a `P-n` is open) |
| take the task folder out of the home, after the closed folder is committed, on the close stop's approval | `close.py <task> remove` (checks `files.zip`, runs `git rm` and commits the removal itself) |
| bring a closed task back | `close.py <closed-folder> restore` (checks out the folder from the `restore:` commit and extracts `files.zip`; commits nothing) |
| list the items closed tasks left open, across the home | `close.py [--home DIR] --open-items` (the open `P-n` and `FU-n` of every `tasks/<repo>/closed/<task>/`, by repo and task; the home defaults to `config.yaml`'s) |
| close one of them in the file it lives in | `close.py [--home DIR] --close-item <task> <id> [--status done\|dropped]` (`<task>` the closed folder's name or slug; writes `status` and `closed`, commits nothing: commit the home) |

Statuses are never typed, and what stays hand-written is listed in `format.md`, Status.

## Home and task folder

`<skill-dir>/config.yaml` holds `home`, the central folder. When it is missing, ask for it and write it. The home is one git repository with its own `CLAUDE.md`; read it at the start of a session. When the home does not exist yet, `start` creates it.

Every task lives in `<home>/tasks/<main-repo>/<YYYY-MM-DD-HHMM>-<slug>/` (`tasks/ponto-api/2026-11-15-1430-export-csv/`), written `<task>` below. `/task <target>` finds its folder with `status.py <target>`, where the target is a slug, the folder, a path inside it, an `@tasks/...` mention or an Aha URL: a `Task:` line under the Step line names the folder, and `Focus:` what in it the path points at (a feature, a decision, `pending`...). Exit 2 says why it found none: `Did you mean <slug>?` (confirm in one line, then use that slug), `Closed: <folder>` (say so, and offer its `close.py <closed-folder> restore`), several folders listed, or `Target: not a task - <kind> <what>`, which goes to `start` by its kind:

| Kind | Do |
|---|---|
| `file`, `folder`, `path` | offer `start` with it as the base text; when the text names an id of that file (`S-2` of a findings file), the base text is that id's row. Ids of a file that is not a task never name a task item |
| `Aha record` | `start` it through the Aha extension, without asking |
| `slug` | offer `start` with that slug |

## Free text

`/task <target> <text>` runs `status.py <target> --text "<text>"`, which prints a `Route:` line under the Step, Task and Focus lines; an item id of the task named in the text sets the `Focus` when the target did not. Follow the route:

| Route | Do |
|---|---|
| `step <name>` | that step: read the file the line names |
| `continue` | the step of the Step line |
| `item <ID>` | the step of the Step line, on that item |
| `feedback` | read `steps/feedback.md` |
| `question` | answer it; write nothing unless the answer brings a new fact, which goes to `context/` and the journal |
| `none` | the row below that fits the text |

| The text is | Do |
|---|---|
| a question | as the `question` route |
| a request: a one-off action (a page, a PR's base, a VM check) | do it; journal it only when the task's state changes |
| a fact: something happened outside (a deploy, a PR approved, a reviewer's answer) | record it where it lands: `validate`, `close P-n`, a decision or a journal note |
| new work that is not this task | offer `start` |
| a step, an item, feedback or continue in other words | that route's row |

A mid-session prompt is not routed by the script: when it brings a new intent (feedback, a question, a request, a fact, new work), take the same row.

## Extensions

An extension holds the rules of one kind of source, in `<skill-dir>/extensions/<name>/`. This file only recognises when to use it:

- **Aha**: `/task <id>` where the id looks like `<PREFIX>-<n>` or `<PREFIX>-<n>-<m>` (`AHSMT-85-2`). When `read_records` finds it, read `<skill-dir>/extensions/aha/aha.md` before the first step and follow it together with this file, step by step; when it does not, ask whether the id is a typo before starting a plain task. Any other id is a plain task.

## Ground rules

- **Facts are looked up, decisions are asked, unknowns are spiked.** Read the code, the base text and the docs yourself (sub-agents for broad reads) and write what you learn into `context/`. Put to the user only the choices that are theirs. When neither the facts nor the user can pick an option without trying it, propose a spike.
- **From the home, read each repo's `AGENTS.md` / `CLAUDE.md` yourself**: they are not loaded up front from there, and the repo's `.claude/` settings and hooks do not apply.
- **Outbound needs a yes.** Any write to an issue or ticket (a comment, a field, a status), a push, a PR and removing a worktree each wait for the user to approve the exact action in this conversation (**outbound** format). A PR review round is the exception: its push and replies, and the removal of a milestone PR's temporary worktree, whose commits are already on the remote, go out on the judge's pass at its triage, or on the user's answer to that triage in shadow (`steps/feedback.md`). A force push still waits for the yes. Close is the other exception: the removal of the task folder goes out on the close stop (`steps/close.md`), since `close.py <closed-folder> restore` brings it back.
- **One approval format.** Every stop that waits for the user's yes uses the skeleton and the type named at that stop, from `~/.claude/skills/flow/reference/approvals.md`.
- **Ids stay in the task folder.** Code, code comments, commits and the PR body explain the reason in words, without `D-nn`, `NOW-n` or other task ids.
- **Project conventions first.** Commits, branch names, the PR title and the PR body follow what the repo documents (`CONTRIBUTING.md`, its `AGENTS.md` / `CLAUDE.md`, a PR template under `.github/` or `docs/`). For each topic the repo leaves undocumented, use `<skill-dir>/fallback/contributing.md`, and `<skill-dir>/fallback/pull_request_template.md` when it has no PR template. Say in one line which fallback you used.
- **Every change is versioned, in one call.** Each change ends with one `task.py` call that writes its journal note and commits the task folder in the home: the change's own command with `--note X --commit`, or, after a hand edit, `task.py <task> journal --type T --text X --commit`. It runs the `status.py` checks first and commits nothing on a failure. "Journal, commit" in a step means that call. Pass `--message` when the generated title (`docs(ponto-export-csv): decide D-07`) says less than the change (`docs(ponto-export-csv): decide D-07 PR lock`). A commit outside the task folder, such as a closed folder, stays a `git -C <home>` commit.
