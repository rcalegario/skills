---
code: BRIEF
title: "<slug> brief"
date: YYYY-MM-DD
sources: {}   # written by `task.py consolidate`; one hash per group, see docs/brief.md, Brief sources
---

# <slug> brief

## BRIEF-1 Today

How it works now, in a few paragraphs, citing each context section by what it says and its id in parentheses. One picture of today (call tree, file tree, Mermaid) when the shape is the point.

## BRIEF-2 Target

<!-- task:generated requirements -->
<!-- /task:generated -->

Written by `task.py` between the markers (each item and its requirements, with the root decision); never edit it. Below the block, by hand: what becomes true when the task is done, per item (AC-n, X-n), and where it departs from the base text. A `diff` over today's shape when the change is structural.

## BRIEF-3 Path

How we get there: the decided approach, the order of the work, the validations that close each item. A Mermaid `flowchart` when the order is not linear.

## BRIEF-4 Open items

<!-- task:generated open-items -->
<!-- /task:generated -->

Written by `task.py` between the markers (open and proposed decisions, open pending items, by person); never edit it. Below the block, by hand: follow-ups and notes the block cannot know.
