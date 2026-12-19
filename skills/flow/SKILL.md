---
name: flow
description: Lean feature workflow. Plan an optional roadmap, size the work, write spec.md (for people) and feature.yaml (criteria, tasks, checks), get the approval, build task by task with one commit each, prove every criterion and close with a two-axis review. Invoked with /flow (or /flow roadmap).
disable-model-invocation: true
---

# Flow

```
ROADMAP (optional) ──► SIZE ──► SPEC ──► approval ──► BUILD (per task: test → code → verify → commit → verifying) ──► CLOSE (suite → checks → review → finish)
```

`<skill-dir>` is the folder holding this file. Run the script as `python <skill-dir>/scripts/flow.py <command> <feature>` from the project root (`python3` or `py -3` where `python` is missing). When the specs live outside the repo (a task folder from another skill), add `--specs <dir>`: `.specs/` paths in this skill then mean that folder, and `--root` stays the git repo whose commits the script records. It needs PyYAML.

Every status change, the roadmap approval and the feature skeleton go through the script; content (criteria, tasks, checks) you edit by hand, then run `check`. A non-zero exit means stop and fix what it prints.

| When | Command |
|---|---|
| A feature is chosen | `new <feature> --title T --size S\|M\|L [--roadmap F1.1] [--test CMD]` (`--test`: the whole-suite command; a `/task` story adds `--repo`, `--decisions`, `--validations`; `--stage-reviews`: a feature that only carries the stage reviews, with no tasks until a finding needs a fix, see `steps/close.md`; `--pr-feature`: a PR's own feature, kept like a stage-reviews one, with no `--roadmap`) |
| The user approved the roadmap | `roadmap --approve` |
| After any hand edit | `check <feature>` |
| The user approved (M: spec and tasks; L: each in its turn) | `approve <feature> spec`, then for L `approve <feature> tasks`; add `--by judge` when the `task` skill's judge gave the approval |
| Starting a task | `set <feature> T<n> doing` |
| The task's commit is made | `set <feature> T<n> verifying` (records `HEAD`, refused when its subject is not the task's `commit`; `--commit <sha>` on resume or for an earlier commit) |
| A criterion's checks ran | `set <feature> AC<n> pass\|fail`: a task turns `done` when every check of the criteria it covers passes, and goes back to `verifying` when one fails |
| A review finding | `finding <feature> --text T --source S [--severity --confidence --file --line --hunk --fix]`: appended to `review.yaml` as the next `R-n`, with no outcome yet. Add `--action fix --task T<n>` or `--action wontfix --reason R` when the outcome is already known. `S` is `spec-review`, `standards-review`, `correctness-review`, `tests-review`, `security-review`, `hygiene-review` (milestone), `independent-review` (whole branch), `pr-comment` (add `--comment-id N`, the GitHub comment id), `ci` (a failing check of the PR) or `user` |
| The outcome of a finding | `finding <feature> R-n --action fix --task T<n>` or `--action wontfix --reason R` (replaces an earlier outcome) |
| A clean review call, after it ran | `finding <feature> --none --axes spec,standards`: adds the axes to `axes`, beside any findings (with no findings, M and L need both spec and standards) |
| The feature's PR is open | `pr <feature> --url U` |
| Every task committed (`verifying` or `done`) | `review <feature>` |
| Every check `pass` and every finding in `review.yaml` has an outcome | `finish <feature>` |
| Resuming, or "where are we" | `roadmap`, `status <feature>` |

`approve` and `roadmap --approve` record the user's approval (or the judge's, with `approve --by judge`): run them only in the turn that approval is given.

Every stop that waits for the user's yes uses the skeleton and the type named at that stop, from `<skill-dir>/reference/approvals.md`; a stop that names a judge category goes first through its **Who answers** section.

## Steps

Before acting on a step, read its file.

| Step | Read | When |
|---|---|---|
| `roadmap` | `steps/roadmap.md` | `/flow roadmap`, or no roadmap exists and the work spans several features |
| `spec` | `steps/spec.md` | a feature is chosen: size it, then (M, L) write and approve its spec |
| `build` | `steps/build.md` | the feature is approved |
| `close` | `steps/close.md` | every task is committed |

**S path.** A feature sized S follows its row of the Size table (`steps/spec.md`): a plan in chat, one yes, the BUILD loop; then run the affected tests, commit, done. A fix-up feature that carries the branch reviews (`task` review) is S but takes the full CLOSE.

## Project rules come first

Before sizing, read the project's root `CLAUDE.md` / `AGENTS.md` and the ones in each area the work touches. They own everything project-specific: how to run tests, commit conventions, feature naming, runtime constraints, licensing. Where they disagree with this skill, they win.

Facts are looked up in the code and docs, never asked. Decisions that belong to the user are asked, never assumed.

## Resume

Run `flow.py roadmap` when there is a roadmap, then `flow.py status <feature>`, and read the feature's `spec.md` and `feature.yaml`. When the file disagrees with `git log` (a task commit exists but the task has no `sha`), git wins: run `flow.py set <feature> <task> verifying --commit <sha>` for that task, then continue from the frontier.

## Companion skills

Load each when its step says so: `grilling` (stress-test a spec), `tdd` (each task, when the project has tests), `prototype` (a spike task), `code-review` (CLOSE). Without one, do the step inline: grill as numbered questions with your recommended answer; write the test before the code; review the diff against the spec yourself.

Generated documents: headings in English, prose in the project's language, identifiers never translated.
