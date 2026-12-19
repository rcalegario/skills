---
name: code-review
description: "Review the changes since a fixed point (commit, branch, tag or merge-base) with one or more reviews, each a question run by its own sub-agent in parallel and reported side by side; by default Spec (does it do what the spec asked?) and Standards (does the code follow this repo's documented standards?), and --reviews picks others. Use when the user wants to review a branch, a PR or work in progress, or asks to \"review since X\"."
---

Review of the diff between `HEAD` and a fixed point the user supplies. Each **review** is one file in `reviews/` (`reviews/<name>.md`) holding the question it answers and everything this router needs to run it: its model, what it needs looked up first, what its sub-agent gets, when it is skipped, its heading and its place in the report. The reviews run as **parallel sub-agents** so they don't pollute each other's context; this skill then aggregates their findings. It edits no file; given a feature folder, it records the findings in that feature's `review.yaml` through `flow.py` (step 6).

## Call

```
/code-review [--reviews <list>] [--pr <file>] [--goal "<sentence>"] <fixed-point> [--feature <folder> --root <root> --specs <specs>]
```

`--pr` is the PR the change will open: a Markdown file with the title on its first line and the body below it. `--goal` is one sentence of what the change delivers and for whom. Both are inputs like the spec: only a review whose **Needs** asks for one uses it, and the others never see it.

`--reviews` takes a comma-separated list of review names (`--reviews standards`, `--reviews spec,standards`); without it the list is `spec,standards`. The known reviews are the files in `reviews/` (`reviews/<name>.md`). When the list names a review with no file there, stop before any other step with one line: "Review stopped: unknown review `<name>` (known: <files in reviews/, without `.md`, comma-separated>)." No sub-agent starts.

## Process

### 1. Pin the fixed point

Whatever the user said is the fixed point (a commit SHA, branch, tag, `main`, `HEAD~5`). `/flow` passes its `base`. If none was given, ask for it.

Run `git rev-parse <fixed-point>` first. When it fails, stop with one line: "Review stopped: `<ref>` is not a valid ref." Then capture the diff command once, `git diff <fixed-point>...HEAD` (three-dot, so the comparison is against the merge-base), and the commits with `git log <fixed-point>..HEAD --oneline`. When the diff is empty, stop with one line: "Review stopped: no changes between `<ref>` and `HEAD`." No sub-agent starts for nothing.

### 2. Read the listed reviews

Read `reviews/<name>.md` for each review in the list, and no other file of `reviews/`. Each file opens with these lines:

| Line | Holds |
|---|---|
| **Heading** | the section heading of its report |
| **Order** | its place in the report, lowest first |
| **Model** | the `model` option of its sub-agent call |
| **Needs** | what to look up before it runs (step 3), or `nothing` |
| **Gets** | what its sub-agent receives besides the diff, the commits and its brief |
| **Skipped** | when it does not run, and the line its section shows then (absent: never skipped) |

### 3. Look up what the reviews need

Run each listed review's **Needs** lookup, as its file describes it. When two reviews need the same lookup (the same section or reference file), run it once and give both the result. Then drop each review whose **Skipped** condition holds.

### 4. Spawn the reviews in parallel

Issue the remaining sub-agent calls together, each with the `model` its file names and `subagent_type: code-reviewer`, and wait for all. That agent (`agents/code-reviewer.md`, linked by the repo's `SETUP.md`) gives each reviewer only Bash, Read, Grep and Glob, without the other tools and the skill listing; Bash can write, so only its prompt keeps a reviewer from editing. When the calls fail because the agent type `code-reviewer` is not found (today: `Agent type 'code-reviewer' not found`), issue them again without `subagent_type`, and end the report with one line: "Reviewers ran on the default agent: code-reviewer is not installed (SETUP.md)." Each gets the diff command, the commit list, what its file's **Gets** line names and its file's **Brief**, and answers one line per finding in the format of `reference/findings.md` (pasted into its prompt), with the line number of the file as it stands at `HEAD`. It gets nothing else: a PR, a spec, a goal or an earlier finding reaches only a review whose **Gets** names it.

### 5. Aggregate

Present each listed review's report under its **Heading**, in **Order**, verbatim or lightly cleaned; a review not in the list has no section. Do **not** merge or rerank findings across reviews: each answers its own question (see _Why separate reviews_). A skipped review keeps its heading with the line its **Skipped** gives.

End with one summary line per review: how many findings, and the worst one within that review. Never pick a single winner across reviews.

### 6. Record the findings (only with `--feature`)

When the caller passed `--feature <folder>` (with the `--root` and `--specs` of its `flow.py` calls), the review is kept in that feature's `review.yaml`, which `flow.py` owns: it creates the file, numbers each finding `R-n` and checks it. Never write `review.yaml` by hand.

- `flow.py` is the sibling skill's script, `<skill-dir>/../flow/scripts/flow.py`. When it is not there, record nothing and add one line to the report: "Not recorded: flow.py not found."
- For each finding of every review that ran, in report order, run:

  ```bash
  python <flow.py> --root <root> --specs <specs> finding <feature> --text "<what is wrong>" --source <source> \
    --severity <severity> --confidence <confidence> --file <file> [--line <line>] --hunk "<hunk>" --fix "<fix>"
  ```

  Each value comes from the finding's line as the sub-agent wrote it (`reference/findings.md`); `--line` is left out when the file is `-`. Give no `--action`: the outcome is the caller's to decide.
- When every listed review ran and none has a finding, run `finding <feature> --none --axes <list>` once instead, naming exactly the reviews that ran, comma-separated as in the call. When a listed review was skipped, record only the findings of the others (no `--none`), and say in the report that the skipped part was not reviewed.
- When a call exits non-zero, stop recording, and report the command, its output and the findings left unrecorded under the summary: `review.yaml` then holds only the findings before it.

End the report with the ids `flow.py` printed (`R-1`..`R-n`, or "clean review recorded").

Without `--feature`, nothing is recorded and no file is edited.

## Why separate reviews

A change can pass one question and fail another: code that follows every standard can implement the wrong thing, and code that does exactly what was asked can break the project's conventions. Each review runs in its own context and reports in its own section, so one review's verdict never masks another's.
