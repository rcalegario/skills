# Brief

For maintainers: what the `task` scripts do on their own. Agents follow `../reference/format.md`; this file explains the behaviour behind it.

## Brief sources

Only `task.py consolidate` writes `brief.md`: it stamps the date and the sources and writes the two blocks below; every other command leaves the file byte for byte as it was. It refuses (exit 1) and writes nothing when a block has no end marker, when a missing block has no heading to go under, or when the brief cites an id that does not exist, a superseded or dropped decision, or a dropped item or a requirement of one. The ids are read once the blocks are written, so what an old block cites refuses nothing.

`consolidate` stamps `sources` in the brief header: one 12-hex hash per group, over what a person writes and never over what a script stamps.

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

Line endings and the layout of the YAML do not change a hash. A group that differs, or a missing one, gives `status.py` one warning with the date and the groups (`brief.md: snapshot of 2026-11-19; context, decisions changed since`); a brief with no `sources` gives its date alone (`brief.md: snapshot of 2026-11-19`), and `with no date` takes the place of `of <date>` when the header has no valid one. Neither the step nor the checks look at the brief: its old blocks, its headings and the ids it cites fail nothing. Pending items, the roadmap, validations, the journal and the README are not hashed.

## Brief requirements

BRIEF-2 starts with a block that `consolidate` writes from `acs.yaml`: each item, in file order, and under it each of its requirements with its root decision, each text on one line (newlines and runs of spaces become one space). Items and requirements that are `dropped` stay out. A root that is `superseded` shows the active end of its `superseded_by` chain, and `(no active root)` when the chain ends in a dropped decision or nowhere. The hand-written target goes below it; nothing between the markers is edited by hand.

```markdown
## BRIEF-2 Target

<!-- task:generated requirements -->
- **AC-1** Users get the report out of the app
  - AC-1.1 (D-01) The report downloads as CSV
<!-- /task:generated -->

Where the target departs from the AC text, written by hand.
```

With no item or requirement left, the block holds `None: acs.yaml has no requirements.` The markers, and the insertion under a `## BRIEF-2` heading that has none, work as for the open items below.

## Brief open items

BRIEF-4 starts with a block that `consolidate` writes from the decisions and `pending.yaml`: the open and proposed decisions and the open pending items, grouped by person like the Agenda of `status.py`. Hand prose (notes the block cannot know) goes below it; nothing between the markers is edited by hand.

```markdown
## BRIEF-4 Open items

<!-- task:generated open-items -->
**me**
- D-07 (proposed) Lock the PR - awaiting spike V-03

**PO**
- P-2 (pending) Ask for the vCenter snapshot
<!-- /task:generated -->

A note written by hand.
```

With nothing open, the block holds `None: no decision is open or proposed and no pending item is open.` A brief with a `## BRIEF-4` heading and no markers gets the block inserted under the heading at the next `consolidate`. Every byte outside the markers stays as written.
