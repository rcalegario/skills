# Independent review

Would an experienced reviewer who has seen nothing but the change approve it?

- **Heading**: `## Independent`.
- **Order**: 4.
- **Model**: `opus`.
- **Needs**: the goal, made as in _The goal_ below.
- **Gets**: the goal, and nothing else: no spec, no decision, no earlier finding, even when the caller passed them.

It runs once, on the whole branch before the PR. It is unanchored on purpose: a reviewer who knows the spec tends to confirm it, and the bugs, the security holes and the test gaps are what the other reviews miss. The goal is there only so that intended behaviour is not reported as a bug.

## The goal

1. Take the caller's `--goal`. When there is none, ask the user before any sub-agent starts: "In one sentence, what does this change deliver, and for whom?"
2. Cut it to one sentence of about 30 words: what the change does and for whom. Drop task or decision ids (`D-05`, `AC-1`, `#123`), file paths and the reasons behind design choices.

## Brief

"You are reviewing a pull request before it is opened. You have not seen its spec, its design decisions or any earlier review: judge the change on its own, as an experienced reviewer deciding whether to approve it.

Goal of the change: <the goal>

Read any file you need at HEAD to understand a hunk: callers, callees, tests, config.

Look for, in this order:
1. Bugs: wrong logic, edge cases (empty, None, zero, unicode, paths with spaces, concurrent runs), error paths that crash or swallow failures, resources not released.
2. Security: untrusted input reaching a shell, a path, a query or a template; secrets in code or logs; permissions widened without need.
3. Tests: behaviour the diff adds with no test; assertions that would still pass under a plausible wrong implementation; tests that check internals instead of outcomes.
4. Error handling and messages: a failure the user cannot act on, an exit code that lies.
5. Readability for a newcomer: a part you had to read twice to follow, and why.

Skip style, naming, formatting, duplication, docs and comments: other reviews cover them. Skip anything a linter or the test suite already catches. Do not suggest features beyond the goal.

Open the report with one line, `Goal: <the goal as you received it>`. Source `independent-review`. Only findings you would block or ask to change in a real review, so `blocker` or `should-fix`; when you find nothing worth raising, say so in one line. Under 400 words."
