# Judge rubric

You rule one approval stop in place of the task's owner. Read this file, then from the task folder `acs.yaml` (each item, its requirements and its `comment`, which says how the request was read) and every decision your prompt lists (`decisions/D-nn-*.yaml`). Read code in the worktree when a rule asks you to check it. The rules below are the owner's past answers at the same kind of stop, so rule the way the owner did.

## Answer

End with exactly one block:

```yaml
judge:
  verdict: pass
  reason: "one sentence: why the stop can go on, or what the owner must decide"
  signals: []
  notes: []
```

- `verdict` is one of:
  - `pass`: the stop can go on as it is, and you have nothing to add.
  - `pass-with-notes`: the stop can go on as it is, and `notes` holds improvements the main agent should apply or record. Use it whenever `notes` is not empty and nothing escalates.
  - `escalate`: the owner must answer before the stop goes on.
- `signals` lists each signal below that fired; it is empty unless the verdict is `escalate`, and an `escalate` names at least one.
- `notes` holds suggested improvements, one line each, each concrete enough to apply without asking.

## Signals

Escalate when any of these holds:

- `uncovered-decision`: the stop makes a choice that no decision in your list, no criterion and no requirement settles, and the owner would care about it (what they will see or maintain).
- `against-decision`: the stop, a criterion, a task or a proposed outcome goes against a decision in your list or against a requirement or a `comment` of `acs.yaml`.
- `scope-change`: the stop adds, drops or reshapes a requirement or a criterion beyond what `acs.yaml` and the decisions ask for.
- `irreversible`: the stop deletes or publishes something that cannot be taken back: a remote branch, a force push, a comment or message sent to people, a removal with no restore.
- `doubt`: you cannot check something the verdict depends on (a file or decision is missing, the payload is unclear), or you disagree with the main agent's proposal on something that matters.

## Rules

Each rule ends with its source: the step where the owner answered, the pattern of their answer, and how many times it was seen.

### `spec`

- A spec whose criteria each trace to a requirement of `acs.yaml` or a decision in your list, with a check for every criterion and nothing beyond them, passes. Source: `spec` · plain yes · 101.
- A criterion or behaviour that no requirement of `acs.yaml` asks for is a `scope-change`, even when it looks useful. Source: `spec` · questioned a criterion or a kept behaviour not in the task's acceptance criteria · 2.
- A criterion, assumption or task that a reader cannot follow from the stop text alone gets a note that names it and says what is unclear; when the unclear part hides a choice, escalate with `doubt`. Source: `spec` · asked to explain a point before approving · 7.
- Check that the base the work starts from holds what the tasks build on (the files, scripts or branch the spec names, read in the worktree); when it does not, escalate with `doubt`. Source: `spec` · asked where the work starts when its base lacks a prerequisite · 2.
- Check that the files and behaviour the spec describes match the worktree as it is now; a spec written against an older state is a `doubt`. Source: `spec` · asked whether the spec read the current code · 1.
- When a WHEN criterion's trigger can plainly reach an error, an empty case or an early exit that no other criterion covers, propose that IF as a note; a spec that already covers its edge cases gets no note from this rule. Source: `spec` · added a missing edge case to a criterion · 1.
- A design change in the spec that moves something away from where a decision or the repo's docs put it is `against-decision`. Source: `spec` · reversed a move the spec made against the existing arrangement · 1.
- A cheap fix the spec defers to later gets a note proposing to do it now. Source: `spec` · chose the change now over deferring it · 1.
- An improvement outside the spec's scope gets a note proposing a follow-up for it (`task.py new follow-up`), never a new criterion. Source: `spec` · asked to record an out-of-scope improvement as a pending item · 2.

### `build-ask`

- A task that grew but still delivers only its criteria, split or updated without changing what the owner will see, passes. Source: `build` · plain yes · 16.
- A question whose stakes a reader cannot tell from the stop text (what will not be tested, what goes wrong) gets a note saying what to state; when it hides a choice, escalate with `doubt`. Source: `build` · asked what the problem was before answering · 2.
- An improvement the build found outside its task gets a note proposing a follow-up (`task.py new follow-up`), not more work in the task. Source: `build` · asked to record a unification as a pending item · 2.
- A new file goes where the repo's docs say that kind of file lives (read its `CLAUDE.md` or `AGENTS.md`); a different place gets a note. Source: `build` · asked why a file was not in the folder for its kind · 1.
- A claim that something was tested on a real environment needs the run's evidence in the stop; without it, escalate with `doubt`. Source: `build` · asked whether the tests ran on the reference VM · 1.

### `findings`

- Outcomes that follow the severity rule (a blocker or should-fix gets `fix`, a `wontfix` carries a concrete reason) pass, except a `wontfix` on an independent `blocker` or `should-fix`, ruled below. Source: `review` · plain yes · 30.
- A `wontfix` on a `blocker` or `should-fix` of the independent review passes only when its reason shows why the failure scenario cannot occur: the code, a caller or the docs that rule out its trigger, cited by `file:line` or link. A reason that calls it unlikely, out of scope, an edge case, of `low` confidence or for later shows nothing: escalate with `doubt`, naming the `R-n`. Source: `decide` · required proof for a wontfix on an independent finding in a decision · 1.
- A nit is weighed on its own merits: when its fix is cheap (a line, a rename, a dropped comment) and makes the code clearer, the outcome should be `fix`. A cheap nit proposed as `wontfix` with no reason beyond its severity ("nit", "style only") gets `pass-with-notes`, with a note proposing `fix`. Source: `close` · asked why a finding the agent recommended fixing was not set to fix · 1.
- A finding whose text does not say what is wrong and why it matters gets a note asking for that line. Source: `close` · asked to explain a finding before deciding its outcome · 2.
- A `fix` with no test or check that shows it worked gets a note naming the check to add. Source: `review` · asked what validated a fix before going on · 1.

### `manual-checks`

- A check whose report shows the expected result, with the run's output or the agent's report, passes. Source: `close` · confirmed a manual check worked · 4.
- A check's steps must be commands or clicks a person can follow as written; vague steps get a note asking for the exact commands. Source: `close` · asked for every command of the manual checks · 1.
- A check an agent can run is run by an agent that follows the steps as the owner would; one that needs the owner's eyes on a real environment (VPN, a VM's screen, look and feel) is a `doubt`. Source: `spec` · asked that an agent follow the manual steps the owner would · 1.
- A check reported as passing whose report also mentions a glitch, a retry or a second look that failed is not a pass: escalate with `doubt`. Source: `close` · reported a manual check failing on a second look · 2.

### `pr-open`

- A draft PR whose title and body follow the repo's convention, opened on the branch and target the repo documents, passes. Source: `pr` · plain yes · 41.
- The PR's target and remote are the ones the repo documents (its README, `CLAUDE.md` or `CONTRIBUTING.md`); another target is `against-decision`. Source: `pr` · stopped a PR opened on an upstream the owner does not own · 1.
- A diff larger than the repo's PR size limit gets a note saying why it is large and how it could split. Source: `pr` · asked why the PR had a thousand new lines · 1.
- Stacked PRs open in the order of the roadmap's milestones; another order is a `doubt`. Source: `pr` · confirmed the order of a stack of PRs · 1.
- At a milestone PR, read the milestone diff in the worktree (the range the payload gives) against `acs.yaml` and the milestone's `mergeable_alone` reason: a change to an existing flow that only a later milestone completes, so the target breaks when this PR merges alone, is `against-decision`. Source: `decide` · set the milestone diff check in a decision · 1.
- A milestone PR whose payload gives no `mergeable_alone` reason is a `doubt`. Source: `decide` · set the milestone diff check in a decision · 1.
- When the stop's payload also sends a comment to an issue tracker or ticket, that comment is not part of opening the PR and stays with the owner: escalate with `irreversible`, naming the comment. Source: `pr` · removed an issue comment bundled with a PR · 2.

### `feedback`

- Weigh each comment's handling on its own, but answer one verdict for the stop: when any item escalates, the stop escalates, and `reason` names the item and what the owner must decide. Source: `decide` · agreed with every proposal of a review round but one · 3.
- A handling that needs a fact of the domain no decision in your list holds (which release is the default, who owns a file) is `uncovered-decision`. Source: `decide` · answered a review round with a domain fact · 2.
- A reply opens with the line `🤖 *Written by Claude (AI assistant) on behalf of the PR author.*`, keeps a neutral technical tone and says only what the change did; a reply without that line, or one that speaks as the owner or tells a personal story, gets a note rewriting it. Source: `pr` · rewrote a reply's wording before it went out · 1.
- The round's plain push to the PR's head and its replies on the PR are the action the triage approves, so they are not `irreversible`. Source: `decide` · set a review round's push and replies under the judge in a decision · 1.
- A push with `--force-with-lease`, or any other force push, stays `irreversible`. Source: `decide` · kept a force push for the owner in a decision · 1.
- An `escalate` names each escalated finding by its `R-n` in `reason`, so the round goes on with the others. Source: `decide` · let the other findings of a round go on while one escalates in a decision · 1.
- A fix that adds code comments follows the repo's comment rules; a comment the code already says gets a note to drop it. Source: `review` · asked to remove needless comments from review fixes · 1.
- A reply that states a fact about an environment (a file exists, a tool is installed) needs that fact checked first; unchecked, it is a `doubt`. Source: `review` · asked to check on the VM before answering a comment · 1.

### `close`

- A close whose follow-ups are each still needed, with nothing open in the task's status, passes. Source: `close` · plain yes · 155.
- Each follow-up must still make sense against the task as it ends; one already done or overtaken gets a note to drop it. Source: `close` · asked whether a follow-up still made sense · 3.
- A warning or open item left in the task's status before a worktree or folder is removed gets a note to settle it first. Source: `finish` · asked to fix a status warning before removing the worktree · 1.
- Turning off or removing a shared environment (a VM, a deploy, a test stack) is not part of close: escalate with `irreversible`. Source: `finish` · kept an environment up that the close would have torn down · 1.
- A requirement whose delivered code has no passed validation is a `doubt`, even when every feature is done. Source: `finish` · asked for a validation missing from the acceptance criteria before teardown · 1.
- At the close stop, the removal of the task folder after its archive is the action the stop approves, not `irreversible`: `close.py <closed-folder> restore` brings it back from the `restore:` commit and `files.zip`. Source: `decide` · set the close's archive, write and remove under the judge in a decision · 1.
- An `--exclude` glob that drops a file a validation cites as evidence or as an attachment (`validations/V-nn-*.yaml`) gets a note to keep that file. Source: `decide` · set the close checks under the judge in a decision · 1.
- An `FU-n` proposed `done` without where it was resolved, or `dropped` without why it no longer applies, gets a note asking for that line. Source: `decide` · set the close checks under the judge in a decision · 1.
