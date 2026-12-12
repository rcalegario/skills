# Findings

Every sub-agent reports findings in this shape, so the report is uniform and step 6 can record each one through `flow.py finding` without rewriting it.

## One finding, one line

```
- [<severity>, <confidence>] <file>:<line> - <what is wrong>. Hunk: `<the quoted line or lines>`. Fix: <what to change>. Source: <source>
```

- `<what is wrong>` names the concrete case: the input, the state or the reader that goes wrong. No concrete case, no finding.
- `<file>:<line>` is the line number in the file as it stands at `HEAD` (what `cat -n` shows), never a line inside a diff hunk. For a requirement that is **missing**, there is no line: write `-` for the file and quote the spec line in `Hunk`.
- `Hunk` quotes the code (or, for a missing requirement, the spec text) so the reader can check the claim without opening the file.
- `Fix` is a suggestion in one sentence; the skill never applies it.

## Severity

| Severity | Means |
|---|---|
| `blocker` | The change should not merge as it is: wrong behaviour, a requirement missing, a hard breach of a documented standard. |
| `should-fix` | A real problem that is not fatal: partial requirement, scope creep, a documented standard broken in a small way. |
| `nit` | Worth saying, fine to leave: a naming smell, a style preference. Every baseline smell is at most a `nit` or a `should-fix`, never a `blocker`. |

## Confidence

| Confidence | Means |
|---|---|
| `high` | The quoted hunk and the quoted rule or spec line plainly disagree. |
| `medium` | Likely wrong, but it depends on context the reviewer could not fully see. |
| `low` | A concrete case the reviewer could not confirm. Name it, and say what would settle it. |

## Source

The `Source` is the one your brief names (`spec-review`, `standards-review`, ...): a value `flow.py finding --source` accepts.

## A clean review

A review with no finding says "no findings". A review that could not run says why and is not counted as clean.
