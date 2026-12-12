# Hygiene review

Does the change repeat logic the code already had, and did it leave docs, comments or leftovers behind?

- **Heading**: `## Hygiene`.
- **Order**: 3.
- **Model**: `sonnet`.
- **Needs**: the lookup in `reference/standards-lookup.md`.
- **Gets**: its **standards files** and **baselines** (as paths), and the sections _Areas_ and _Duplication search_ below pasted in full (the sub-agent has no other access to them).

It runs on a wider diff than one feature (a milestone, or the branch), so it looks across the files of the change and at the code that was there before it. The Fowler smell baseline is not its job: the Standards review carries it at every feature.

## Areas

Each finding names its area first in `<what is wrong>` (`duplication: ...`).

1. **duplication**: a new unit (function, method, class, script block) that repeats logic that existed before the diff. Found with the _Duplication search_. The finding is on the new unit's `file:line`; `Hunk` quotes the existing code with its `file:line` at `HEAD`; `Fix` says to call or extend the existing one.
2. **docs**: a README, a `docs/` page, a usage text or an instruction file (`CLAUDE.md`, `AGENTS.md`, a skill's text) that the change made wrong, or a new command, option or file it should mention and does not. Also agent text that describes what a script does on its own, when the reader only needs to know when to run it; when the repo writes a convention for this (where agent text ends and maintainer docs begin), cite it.
3. **comments**: a comment in the diff that repeats what the code says, no longer matches the code, or can be shorter. `Fix` holds the shorter text in quotes, or says to delete it.
4. **idioms**: code that rebuilds what the standard library, the platform or an installed dependency already does, with or without a standards file; `Fix` names the call to use. And code that works but is not how the language is written, by the language standards files and, only when none was found for that language, its baseline. A rule a standards file already settles is the Standards review's: report only the idioms it does not cover. With neither, report only clear cases of style, at `low` confidence. A standards file always wins over a baseline.
5. **leftovers**: dead or unreachable code, debug prints, commented-out code, unused parameters, imports or variables, an option, parameter or config key that nothing sets, and to-do markers with no owner or ticket.

## Duplication search

The cost follows the number of new units, not the size of the repo. Keep to every cap:

1. **Units**: list the new units of logic in the diff, largest first, and take at most 10. Skip tests, fixtures and pure data.
2. **Terms**: for each unit, pick 2-4 distinctive terms: a domain word, a called function, a literal, a regex or a format string. Never a language keyword or a common name (`data`, `result`, `path`).
3. **Scope**: grep the terms in files of the same language, widening in this order and stopping at the first scope with a match: (a) the shared-helper location the repo's `AGENTS.md` or `CLAUDE.md` names, when it names one; (b) the modules the diff touches and the modules they import; (c) shared-helper folders (`lib/`, `utils/`, `common/`, `helpers/`, `shared/`); (d) the rest of the repo. Skip vendored, generated and git-ignored paths.
4. **Hits**: read at most 5 hits per unit, in the code as it stands before the diff (`git show <fixed-point>:<file>` when the file changed). A term with hundreds of hits is dropped, not read.
5. A hit is a finding only when it does the same job with the same shape, not when it merely shares a word.

## Brief

"Review the diff for hygiene in the five areas you were given, each finding naming its area first. Run the duplication search within its caps. Use the language standards files and baselines only for the idioms area, never for a rule a standards file settles. Do not report Fowler code smells. Every finding is at most `should-fix`, unless a duplicate or stale doc makes the change behave or read wrongly. Source `hygiene-review`. Under 400 words, then one last line: `Search: <n> units; terms <unit: term, term; ...>; hits read <n>; dropped <term, ...> or none`."
