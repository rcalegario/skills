# Calling the judge

The judge is a goldfish: a sub-agent with a fresh context that reads only, sees no conversation and no CLAUDE.md, and rules one approval stop by the rubric (`rubric.md`). This file says what a step sends it and how to read its answer.

## Spawn

One sub-agent call with `subagent_type: judge` (`agents/judge.md`, installed by the repo's `SETUP.md`). Its tools and effort come from that file; pass `model`: the category's model in this skill's `autonomy.yaml` (`autonomy.example.yaml` when it is missing), which overrides the file's. The prompt holds these lines and nothing else:

```
Stop: <category> · <step> · <target>
Task folder: <absolute path of the task folder>
Worktree: <absolute path of the repo worktree>
Decisions: <the D-nn the stop touches, comma-separated, or none>
Rubric: <absolute path of this skill's judge/rubric.md>

<the stop, exactly as the owner would see it>
```

- `<category>` is one of the rubric's categories under **Rules**: `spec`, `build-ask`, `findings`, `manual-checks`, `pr-open`, `feedback`, `close`.
- The decisions are the ones the stop's feature implements (its `story.decisions`) plus any the stop text cites.
- Give it no summary of the work, no earlier verdict and no opinion: what it needs beyond the stop, it reads.

## Answer

The judge ends with one `judge:` YAML block (shape in `rubric.md`, **Answer**): `verdict` (`pass`, `pass-with-notes` or `escalate`), `reason`, `signals` and `notes`. Take the last fenced block whose first key is `judge:`.

## Record

Write the judge's whole reply to a file in the session's temporary folder with the Write tool, and pass it to `task.py <task> judge --stop <category> --target <target> --answer-file <file>`: the reply quotes code and PR comments, so it never goes through a shell argument. It takes that block, checks it against the rubric and appends it to `judge.yaml` as the next `JV-nnn` with the category's mode and model from `autonomy.yaml`, printing the id, the verdict and who answers: `ask the user: shadow`, `ask the user: escalate`, `ask the user: sample` or `go on: auto`. When it exits 1 the answer or `autonomy.yaml` was malformed: nothing is recorded and the stop goes to the user as before the judge.
