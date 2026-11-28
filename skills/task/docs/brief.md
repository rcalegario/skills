# Brief

For maintainers: what the `task` scripts do on their own. Agents follow `../reference/format.md`; this file explains the behaviour behind it.

## Brief sources

`task.py consolidate` stamps `sources` in the brief header: one 12-hex hash per group, over what a person writes and never over what a script stamps.

```yaml
date: 2026-11-19
sources:
  context: "3f9a1c07be52"
  acs: "9d2e4b60a1f7"
  decisions: "c18b7a5e0d34"
```

| Group | Hashed |
|---|---|
| `context` | the text of `context/*.md` without its `read_on` line; `context/archive/` is left out |
| `acs` | per item and requirement: `id`, `text`, `decision`, `validations`, and whether an item is `dropped`; never a derived `status` |
| `decisions` | per decision: `id`, `title`, `status`, `question`, `decision`, `why`, `consequences` and each option's `name` and `status`; never `date` |

Line endings and the layout of the YAML do not change a hash. A group that differs sends the task to `consolidate`, and the Step line names it (`context, decisions changed after brief.md`); a brief with no `sources` says `brief.md has no sources`. Pending items, the roadmap, validations, the journal and the README are not hashed.

## Brief requirements

BRIEF-2 starts with a block that every `task.py` command rewrites from `acs.yaml`: each item, in file order, and under it each of its requirements with its root decision, each text on one line (newlines and runs of spaces become one space). Items and requirements that are `dropped` stay out. A root that is `superseded` shows the active end of its `superseded_by` chain, and `(no active root)` when the chain ends in a dropped decision or nowhere. The hand-written target goes below it; nothing between the markers is edited by hand.

```markdown
## BRIEF-2 Target

<!-- task:generated requirements -->
- **AC-1** Users get the report out of the app
  - AC-1.1 (D-01) The report downloads as CSV
<!-- /task:generated -->

Where the target departs from the AC text, written by hand.
```

With no item or requirement left, the block holds `None: acs.yaml has no requirements.` The markers, the insertion under a `## BRIEF-2` heading that has none, and the failures of `status.py` (`block requirements is stale`, no block, no BRIEF-2 heading) work as for the open items below. A block whose end marker is gone fails `status.py` (`has no end marker`), and `task.py` leaves that block as it is until it is fixed by hand, while it still writes the other block.

## Brief open items

BRIEF-4 starts with a block that every `task.py` command rewrites from the decisions and `pending.yaml`: the open and proposed decisions and the open pending items, grouped by person like the Agenda of `status.py`. Hand prose (follow-ups, notes out of scope) goes below it; nothing between the markers is edited by hand.

```markdown
## BRIEF-4 Open items

<!-- task:generated open-items -->
**me**
- D-07 (proposed) Lock the PR - awaiting spike V-03

**PO**
- P-2 (pending) Ask for the vCenter snapshot
<!-- /task:generated -->

Follow-ups written by hand.
```

With nothing open, the block holds `None: no decision is open or proposed and no pending item is open.` A brief with a `## BRIEF-4` heading and no markers gets the block inserted under the heading at the next `task.py` command. `status.py` fails when the block differs from what the folder gives (`block open-items is stale`), when the markers are missing, or when the brief has no BRIEF-4 heading to hold them; `task.py sync` fixes the first two. Every byte outside the markers stays as written.
