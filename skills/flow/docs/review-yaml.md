# review.yaml

For whoever maintains `scripts/` (`review.py`).

The review lives beside `feature.yaml`, in `review.yaml`, filled at CLOSE and written only by `flow.py finding`, which creates the file, stamps it and numbers each finding:

```yaml
base: abc1234                  # the feature's base, stamped when the file is created
head: def5678                  # HEAD when the file is created
created: 2026-11-12
axes: [spec, standards]        # the reviews that ran clean (`finding --none --axes`); kept when a finding is added
findings:                      # [] for a clean review (`finding --none --axes spec,standards`)
  - id: R-1                    # assigned by the script
    text: "AC2 test does not cover a quote inside a value"
    source: spec-review        # spec-review | standards-review | correctness-review | tests-review | security-review | hygiene-review (milestone) | independent-review (whole branch, before the PR) | pr-comment | ci | user
    severity: should-fix       # optional: blocker | should-fix | nit
    confidence: high           # optional: high | medium | low
    file: "src/export.test.ts" # optional, the file at HEAD ("-" when nothing points at a line)
    line: 41                   # optional
    hunk: "expect(csv).toContain(',')"   # optional, the quoted code or spec line
    fix: "Add a value with a quote"      # optional, one sentence
    action: fix                # absent until decided: fix | wontfix
    task: T3                   # fix → the task that fixes it
  - id: R-2
    text: "Rename writer module"
    source: pr-comment
    comment_id: 2201           # pr-comment → the GitHub comment id; one finding per comment
    action: wontfix
    reason: "Matches the existing naming."
```

One CLOSE may make several review calls (one per diff range), all recorded in the same `review.yaml`. Each clean call runs `finding --none --axes X`, which adds X to `axes` after the names already there, each once, and leaves the findings as they are. The size M and L rule (both `spec` and `standards`) applies only to a review with no findings, read on the merged `axes`.

A feature closed before `review.yaml` keeps its `review:` block in `feature.yaml`: `check`, `status` and `finish` still read it and warn that it is legacy; `finding` refuses such a feature until the block moves into `review.yaml`, and `check` fails when both exist.
