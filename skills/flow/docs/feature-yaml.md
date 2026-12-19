# feature.yaml

For whoever maintains `scripts/`. `flow.py new` writes the skeleton (`commands.py`, `NEW_EXAMPLES`: each empty list carries a commented example), `check` validates it (`feature.py`), and `approve`, `set`, `review`, `finish` and `pr` write the fields marked below; the agent fills `acceptance`, `tasks`, `checks` and `deferred` (`steps/spec.md`).

```yaml
id: F1.1-csv-export
title: Export the report as CSV
roadmap: F1.1                  # optional: the roadmap feature this delivers
size: M                        # S | M | L
status: draft                  # draft | approved | building | review | done  (changed by the script)
kind: stage-reviews            # optional, written by `new --stage-reviews`: a feature that only carries the stage
                               # reviews. `new` writes its AC1 and check; `tasks` may stay empty, `review` starts
                               # from approved, and `finish` needs review.yaml at any size.
                               # kind: pr, written by `new --pr-feature` (never with --stage-reviews or
                               # --roadmap): a PR's own feature, kept the same way, with an AC1 that names the
                               # independent review; `task` finds it by kind and repo
approved:                      # written by `approve`
  spec: null
  tasks: null
  by: {spec: judge}            # written by `approve --by judge`, only for the steps the judge approved;
                               # a step left out was approved by the user
base: null                     # HEAD when the tasks were approved, written by `approve`; the review diffs from it
test: npm test                 # the whole suite; needed when a check names a test

acceptance:
  - id: AC1
    text: WHEN the user clicks "Export" THEN a CSV with one row per report line and the screen's header downloads
  - id: AC2
    text: IF a value contains a comma THEN it is quoted

tasks:
  - id: T1
    title: CSV writer with header and rows
    covers: [AC1]
    blocked_by: []
    verify: npm test -- export
    commit: "feat(export): let users download the report as CSV"
    status: todo               # todo | doing | verifying | done  (changed by `set`; `verifying` adds `sha:`, the task's commit;
                               # `done` comes only from the checks of its criteria passing)
  - id: T2
    title: Quote values with commas
    covers: [AC2]
    blocked_by: [T1]
    verify: npm test -- export
    commit: "fix(export): keep values with commas in one column"
    status: todo

checks:
  - ac: AC1
    test: "src/export.test.ts > downloads one row per line"
    status: pending            # pending | pass | fail  (changed by `set`)
  - ac: AC2
    manual: "Export a report with a comma in a name, open it in a spreadsheet, see one column"
    status: pending

deferred:                      # ideas that came up and are out of this feature
  - Choose the delimiter.

pr: https://github.com/acme/app/pull/42   # written by `pr`, once the PR is open
```
