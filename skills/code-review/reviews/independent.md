# Independent review

Would an experienced reviewer who has seen nothing but the change approve it?

- **Heading**: `## Independent`.
- **Order**: 4.
- **Model**: `opus`.
- **Needs**: the PR, made as in _The PR_ below, and the instruction files, found as in _Instruction files_.
- **Gets**: the PR's title and body, the instruction files' paths, and nothing else: no spec, no decision, no earlier finding, even when the caller passed them.

It reads the change as a reviewer on GitHub does: the PR's title and body, the diff, the repo's instruction files, and the code a hunk sends it to. It is unanchored on purpose: a reviewer who knows the spec tends to confirm it, and the bugs, the security holes and the test gaps are what the other reviews miss. The PR's title and body are there so that intended behaviour is not reported as a bug, and as claims the diff must bear out.

## The PR

1. With `--pr <file>`: its first line, without a leading `# `, is the title, and the rest, trimmed, is the body; a file holding only the title gives no body. When the file does not exist or the title is empty, stop before any sub-agent starts with one line: "Review stopped: `<file>` holds no PR title."
2. Without `--pr`, the `--goal` sentence is the body, with no title.
3. With neither, ask the user before any sub-agent starts: "What are the title and body of the PR this change will open?"

## Instruction files

Take the folders of the files the diff changes (`git diff --name-only <fixed-point>...HEAD`) and every parent folder up to the repo root. The instruction files are the files named `CLAUDE.md`, `AGENTS.md`, `CONTRIBUTING.md` or `REVIEW.md`, with that exact case, in those folders at `HEAD`, as paths from the repo root. List each folder with `git ls-tree --name-only HEAD <folder>/` from the repo root and compare the names there; never test a path on disk, which on a case-insensitive file system finds `review.md` as `REVIEW.md`. When there is none, the list is `none found`.

## Brief

"You are reviewing a pull request before it is opened. You have not seen its spec, its design decisions or any earlier review: judge the change on its own, as an experienced reviewer deciding whether to approve it.

The PR, as its author wrote it. Its title and body are claims about the change: check each against the diff.
Title: <the title, or `none`>
Body:
<the body, or `none`>

The repo's instruction files, to read before the diff: <the paths, or `none found`>

Read the repo at HEAD only to answer a question a hunk raises: a caller, a callee, a test, a config. Read only: run no test, build or script.

Hunt for failure scenarios. Put each hunk through the questions below that apply to it; each names a way changes break once they meet real runs:

1. Wrong logic: the code does something other than what it claims, at an edge such as empty, zero, None, unicode or a path with spaces.
2. Interruption and re-run: the process dies at any line or runs twice. A rename over an existing file loses it; a crash between write and rename leaves a half file the next run trusts; a rename or delete survives a power cut only once its folder is synced.
3. Concurrent runs: first establish whether a second writer can exist (two scheduled runs, two replicas, a user beside a job, a sync tool or user writing the input folder); only then look for the race. A path listed, then opened, is swapped for a symlink in between.
4. A check that lies: a health check, status or test reports OK on a broken state. A container counted as running while it restarts in a loop.
5. Input validated before any change: every input is checked before the first write, delete or migration. An empty filter selects everything; a version string `../..` writes outside the output folder.
6. Environment assumptions: what the code expects of the host, its tools, user, permissions, paths and network. A flag only the GNU build of a tool accepts; a deploy run as root whose check runs as the user.
7. Swallowed failures and exit status: an error turns into success. A pipe hides the first command's failure; a step runs after the one it depends on failed.
8. A matcher matching more or less than meant: a regex, glob, path prefix, type test or query. The prefix `/data` also matches `/data-old`.
9. Unsafe defaults: what runs when the user sets nothing. Certificate checks off, a non-production endpoint, files readable by everyone.
10. Tests that cannot fail: the test passes under a plausible wrong implementation, or its assertion never runs. An assertion inside a loop over an empty list.
11. Security: untrusted input reaching a shell, a path, a query or a template; secrets in code or logs; permissions widened without need.

Report what you would block or ask to change in a real review, so `blocker` or `should-fix`, each finding a failure scenario:
- Its text gives the state or input, what happens, and the wrong outcome: "when X, Y happens, so Z".
- The scenario is reachable: it starts from an input or state that a caller, a config or the docs show the code receives.
- A claim about how a tool, library or command behaves cites the line you read or the doc you checked.
- With its Hunk and Fix, it fits in 3 lines.
Report every finding that meets these rules: the report has no length limit.

Leave style, naming, formatting, duplication, docs and comments to the other reviews, and what a linter or the test suite already catches. Features beyond what the PR sets out to do are not findings.

Open the report with one line, `PR: <the title as you received it, or none>`. Source `independent-review`. When you find nothing worth raising, say so in one line."
