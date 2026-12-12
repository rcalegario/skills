# Autonomy

For maintainers: what the `task` scripts do on their own. Agents follow `../SKILL.md` and flow's `reference/approvals.md` (**Who answers**); this file explains the behaviour behind them.

`autonomy.py` (`task_autonomy`) holds, per judge category of `verdict.STOPS`, a `mode` and a `model`, and the threshold a category's answers must meet to leave shadow.

## The file

| Path | Role |
|---|---|
| `autonomy.yaml` (skill folder, gitignored) | the owner's modes and models, once any has changed |
| `autonomy.example.yaml` (versioned) | every category in `shadow` with its default model; read while `autonomy.yaml` is missing |

`load()` reads the file in use (`source()`) and raises `Invalid` naming every fault: a YAML error, a category missing or unknown, a `mode` outside `MODES` (`shadow`, `auto`), a `model` outside `MODELS` (`opus`, `sonnet`, `haiku`). `task.py autonomy` and `task.py judge` print it as an `ERROR` and exit 1; `judge` adds that the stop goes to the user.

`flip()` sets one field of one category. It writes `autonomy.yaml`, starting from the example's text when the file is missing, and rewrites only that category's line, so the comments and the alignment stay. Each category must sit on one `<category>: {mode: ..., model: ...}` line; any other shape is `Invalid`.

## Who answers

`task.py judge` records the category's `mode` and `model` in the verdict, then prints `who()` after the verdict:

| Mode | Verdict | Line ends |
|---|---|---|
| `shadow` | any | `ask the user: shadow` |
| `auto` | `escalate` | `ask the user: escalate` |
| `auto` | `pass` or `pass-with-notes`, drawn | `ask the user: sample` |
| `auto` | `pass` or `pass-with-notes`, not drawn | `go on: auto` |

`drawn()` is true with probability `SAMPLE` (0.2). The tests replace it to pick the branch. A sampled stop keeps `mode: auto`: a filled `user_answer` on an `auto` entry is what marks it as sampled.

## Leaving shadow

`meets(answered, agreed, last_misses)` is true when a category has at least `LEAVE_MIN` (15) answers, at least `LEAVE_AGREE` (90%) of them `agree`, and no miss (a `disagree` on a passing verdict) among its last `LEAVE_LAST` (10). The retro at close (`docs/close.md`) proposes `leave shadow` for a `shadow` category that meets it and `back to shadow` for an `auto` one that does not; only `task.py autonomy` changes the mode, after the owner's yes.
