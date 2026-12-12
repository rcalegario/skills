# Approval messages

Every stop where `flow` or `task` waits for the user's yes uses one skeleton and one of five types: **question**, **plan**, **outbound**, **review**, **checklist**. The user reads many of these; the same shape every time lets them find what is asked and what a yes does without reading twice.

Labels below are in English. Write them in the conversation's language (`Approval` → `Aprovação`, `On approval` → `Ao aprovar`); ids, commands, paths and enum values stay as they are.

## Skeleton

```
🛑 **Approval · <step> · <target>**
<what is at stake, in one or two lines>

<the type's body>

**On approval:** <exactly what a yes runs, writes, commits or sends>
➡️ <recommendation> (answer "yes" to approve)
```

- `<step>` is the skill step (`decide`, `plan`, `SPEC`, `pr`, `CLOSE`…), `<target>` what it is about (`round 2`, `F1.2`, `PR #42`).
- **On approval** is required. Name the commands, the files written, the commit and anything sent out. A yes approves only what this line names; anything more needs its own stop.
- Sections of a body come in the order given, and an empty one is left out.

## Who answers

A stop whose step text names a judge category (judge category `spec`) and that runs inside a `/task` task (its specs live in a task folder) goes through the task skill's judge first. Any other stop, and every stop of `/flow` used alone, waits for the user as above.

1. Read the category's `model` in the task skill's `autonomy.yaml` (`autonomy.example.yaml` when it is missing).
2. Spawn the judge on that model, as the task skill's `judge/call.md` says, with the stop exactly as the user would see it.
3. Write its reply to a file in the session's temporary folder with the Write tool, and record it with `task.py <task> judge --stop <category> --target <target> --answer-file <file>`, so the reply's text never goes through a shell. Exit 1: show the stop as today, with no verdict. Otherwise follow the end of the printed line:
   - `go on: auto`: apply the notes and go on without the user. At a `spec` stop, also run `flow.py approve <feature> spec --by judge`. Journal it with `task.py <task> journal`, citing the `JV-nnn`.
   - `ask the user: shadow`, `escalate` or `sample`: show the stop as you wrote it, with the verdict line below before **On approval**, and the notes as proposals: a note is applied only when the user's answer takes it. Then record the answer with `task.py <task> answer JV-nnn --agree`, or `--disagree --why "<the user's words>"` when the user says so or when the judge passed and the user changed the stop. A plain yes, or a question answered and then approved, is `agree`. Say in one line what was recorded, so the user can correct it.

```
⚖️ **Judge** · `pass-with-notes` · JV-nnn · <reason>
- <each note>
...
➡️ <recommendation> (answer "yes" to approve and agree with the judge; add "disagree: <reason>" when you do not)
```

## Cards

No message uses a table. A list of things (options, features, criteria, tasks, checks, steps) is a stack of cards, a blank line between them:

```
**T1 · Write the CSV writer**
- **covers:** AC1
- **blocked by:** nothing
- **commit:** `feat(export): let users download the report as CSV`
```

The title is bold, with the item's id first. Each attribute is one sub-list line with a bold label. A card with a single attribute may put it on the title line after ` · `.

## Enum values

A value from a fixed set is written in inline code. A state value gets a dot by meaning before it:

- 🟢 ok: `pass`, `done`, `chosen`, `decided`, reversible
- 🟡 waiting: `pending`, `proposed`, `recommended`, `open`, `doing`
- 🔴 problem: `fail`, `blocked`, irreversible
- ⚪ out of play: `dropped`, `superseded`

Neutral values (a type, a size, a check kind) get no dot: **size:** `M`, **check:** `manual`.

## question

To choose between options.

Body: an optional **Assumptions** list first (what was taken as given, each with where it came from, so the user corrects it at a glance), then the questions of the round, `---` between them. Each:

```
❓ **Q1 - D-07 <title>**: <the question, with the facts that matter and their context ids>

**A · <option>**
- **how:** …
- **pros:** …
- **cons:** …

**B · <option>**
- …

➡️ <recommended answer>
```

- Word each question so "yes" accepts its recommendation.
- Options are cards, one under the other. A question with no real alternative (confirm a fact or a single proposal) has no option cards.
- A spike is an answer: `➡️ hypothesis: <option>; spike V-nn on <where> settles it`.
- One **On approval** for the whole round: the decisions recorded, the children opened, the commit. The closing ➡️ says how to answer: "yes" for every recommendation, or `Q2: <other>` to change one.

## plan

To approve work before it is built.

Body sections, in this order:

1. **Blockers**: questions that must be answered first, as **question** blocks.
2. **Goal**: one line.
3. **Scope**: `in` and `out`, one line each.
4. **Content**, as cards:
   - requirement split: one card per requirement, with its root decision and validation;
   - roadmap: one card per feature, with milestone, size and blocked by;
   - spec: criteria cards, then task cards (covers, blocked by, commit) with one line on why the first leads, then check cards (criterion → `test` or `manual`);
   - S plan: only Goal and the steps as cards.
5. **Assumptions**: what was taken as given, with where it came from.

**On approval** names the script calls (`flow.py roadmap --approve`, `flow.py approve <feature> spec`, the `acs.yaml` written) and the commit.

## outbound

To let something leave this machine or happen where it cannot be taken back: a push, a PR, a comment, a deploy, a removal, an action on a shared environment.

Body sections, in this order:

1. **Action**: the exact command, in a code block.
2. **Target**: the remote, branch, issue, environment or path.
3. **Payload**: what goes with it, verbatim (the PR title and body, the comment), or the diff size against the repo's PR limit.
4. **Undo**: how to take it back, or 🔴 irreversible.

**On approval** runs exactly the **Action** command and records the link or result.

## review

To settle the outcome of review findings: every review, from any stage (spec, standards, hygiene, independent) and PR comments alike.

Body: one section per review that ran, headed `**<Review>** · <range>` (`**Spec** · since 08b0cea`); a review with no finding keeps its heading with `no findings`. Inside a section the findings are cards, `blocker` first, then `should-fix`, then `nit`:

```
**R-2 · `should-fix` · `src/export.py:41` · A quote inside a value breaks the row**
- **proposed:** `fix` → T4
- the writer joins values with commas without quoting them, so a value holding a quote or comma
  shifts the columns; AC2's test has no such value.
```

- The title line holds the id, the severity, `file:line` (`-` when none) and a one-line summary.
- **proposed** is `fix` (with the task that will carry it) or `wontfix` (with the reason), by the rule:
  - `blocker` → `fix`;
  - `should-fix` → `fix`, unless a concrete reason not to is given on the card;
  - `nit`, or confidence `low` → `wontfix`, with the reason.
- Under it, one to three lines of explanation: what is wrong and why it matters.

Then a **New tasks** section, one card per task the `fix` outcomes add:

```
**T4 · Quote values that hold a quote or comma**
- **covers:** R-2, R-5
- **commit:** `fix(export): keep columns aligned when a value holds a comma`
```

**On approval** names `flow.py finding <feature> R-n --action ...` for each finding, the tasks added to `feature.yaml`, and the commit. The closing ➡️ gives the answer form: "yes" for every proposal, or `R-3: fix`, `R-5: wontfix <reason>` to change one.

## checklist

For checks only the user can run.

Body: one card per check, numbered in the order to run them:

```
**1 · AC2 · An empty list shows the message**
- **steps:** open the report with no rows, click Export
- **expected:** "Nothing to export" appears
```

The closing ➡️ gives the answer form: one line, `1 ok, 2 failed: <what you saw>`. **On approval** names `flow.py set <feature> AC<n> pass|fail` for each line, and that each failure becomes a fix task.
