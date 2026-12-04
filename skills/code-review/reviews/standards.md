# Standards review

Does the code conform to this repo's documented coding standards?

- **Heading**: `## Standards`.
- **Order**: 1.
- **Model**: `sonnet`.
- **Needs**: the lookup in `reference/standards-lookup.md`.
- **Gets**: its **standards files** (as paths) and `reference/smells.md` pasted in full (the sub-agent has no other access to it). Not the baselines: they are idioms, the hygiene review's.

On top of what the repo documents, this review always carries the **smell baseline** in `reference/smells.md`: a fixed set of Fowler code smells that applies even when a repo documents nothing. A documented repo standard overrides it, and every smell is a labelled judgement call, never a hard violation.

## Brief

"Report, per file and hunk, (a) every place the diff violates a documented standard, citing the file and the rule, and (b) any baseline smell you spot, naming it and quoting the hunk. Documented-standard breaches can be hard; baseline smells are always judgement calls, at most `should-fix`, and a documented repo standard overrides the baseline. Skip anything tooling enforces. Source `standards-review`. Under 400 words."
