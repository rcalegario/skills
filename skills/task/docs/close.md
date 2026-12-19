# Close

For maintainers: what `scripts/close.py` does on its own, with `scripts/archive.py` and `scripts/closing.py`. Agents follow `../steps/close.md`; this file explains the behaviour behind it.

`close.py <task> check` reads the task once (`status.Task`) and prints one `OPEN:` line for each thing that keeps it from closing, in this order, then exits 1; with none it prints `close check: nothing open` and exits 0. A folder without `acs.yaml` is refused with exit 2, as `task.py` does.

| Order | Open when | Line |
|---|---|---|
| 1 | a README repo has a `worktree` | `<repo>: worktree <path> remains` |
| 2 | a PR of a repo's features is not `MERGED`, or is `MERGED` into a base other than the repo's `target` (a stacked PR) with a merge commit that GitHub's compare API does not find in the `target`, or cannot be asked about, and that no parent PR carries (a stacked PR squash-merged by hand into the head branch of another PR of the repo's features counts when that PR counts, up the chain, and the child merged strictly before it; so a carried PR counts even when the compare on its own merge commit fails), or a local-merge repo's branch (or each task commit once the branch is gone, except a task with its own `repo`) is not in its `target` | the line `task.py merged` prints (`commands.unmerged()`) |
| 3 | a PR's own feature (`kind: pr`) is not `done` | `<feature>: PR feature is open` (`commands.open_pr_features()`) |
| 4 | a decision is `open` or `proposed` | `D-nn is <status>` |
| 5 | a validation, spike included, is neither `passed` nor `dropped` | `V-nn is <status>` |
| 6 | a pending item is `open` | `P-n is open` (`closing.open_pending()`) |
| 7 | a `status.py` check fails | the failure as `status.py` words it |

- A task whose README has `abandoned` skips orders 2 and 3: its work was not meant to reach the target, and its PR features stay open on purpose, since abandon records nothing in them.
- The merge is asked of `gh` and git again on every run, even on a repo whose README records `merged`: the step reads only the field, the close acts on what is true now.
- An item's `pr_note` does not excuse its validations: they let `review` and the PR through, not the close.
- An open pending item is something the task still lacks, so it holds the close, in an abandoned task too; `task.py close` or `task.py defer` clears it. An open follow-up does not hold it.
- Every line is listed in one run, so one look shows all that is left.

## preview and archive

`close.py <task> preview [--exclude G]...` and `close.py <task> archive [--exclude G]...` work on the files git ignores in the task folder: `git ls-files --others --ignored --exclude-standard -z` run there, minus any path under a `__pycache__/` or `.pytest_cache/` folder. Versioned files are not theirs: they leave with the task folder's history.

Both refuse first, with exit 1 and one `OPEN:` line each, writing nothing:

| Open when | Line |
|---|---|
| a README repo has a `worktree` | `<repo>: worktree <path> remains` |
| git lists a nested repository (a path ending in `/`) | `<path> is a nested repository` |

The files under a worktree or a nested repository belong to that repository, so neither command reads them.

A file whose task-relative path matches an `--exclude` glob (`fnmatch`, so `*` also crosses `/`) is dropped: its size is read, its content never. Every other file is hashed with SHA-256 and grouped by hash.

`preview` prints, and writes nothing:

```
close preview: <n> files, <total of all, dropped included>
  <path>  <size>                      one line per kept file, in git's order
duplicates <size> x<n>:               one block per hash shared by two or more files
  <path>
dropped:
  <path>  <size>
archive: <distinct hashes> entries, <one copy each>; saved by dedup: <sum of size x (n-1)>
```

With no file left it prints `close preview: no ignored files`. Sizes have one decimal in B, KB, MB or GB (base 1024).

`archive` writes the closed folder, the task folder's sibling `../closed/<task>/`:

- `files.zip`: one entry per hash, named `<sha256><suffix>`, the suffix lowercased from the first path with that content. An entry whose suffix is `.tgz`, `.gz`, `.xz`, `.zip`, `.bz2`, `.zst` or `.7z` is stored, any other deflated. The zip is written as `files.zip.part` and renamed once complete, so an interrupted run leaves no `files.zip`; an existing `files.zip` is refused with `ERROR: <path> exists` and exit 1.
- `manifest.yaml`: `task` (the folder name) and `files`, one row per listed file in git's order: `path`, `entry`, `sha256`, `size` (bytes), or for a dropped file `path`, `size` and `dropped: true`.

With no ignored file it still writes an empty `files.zip` and `files: []`. It prints the two paths. Each kept file is read twice (hash, then zip), which keeps `preview` free of writes.

## retro

`close.py <task> retro` lives in `scripts/retro.py`, which `close.py` loads by file path as `task_retro`. It writes nothing.

It reads every `judge.yaml` of the home the task folder sits in: `<tasks>/*/*/judge.yaml` (open tasks, this one included) and `<tasks>/*/closed/*/judge.yaml` (the copies `write` keeps), `<tasks>` being the task folder's grandparent. A closed copy whose task folder is still in place (a restored task) is left out, so each task counts once. Only answered entries count (`user_answer` `agree` or `disagree`, in any mode), ordered by `date`, then task folder name, then position in the file. A miss is a `disagree` on a `pass` or `pass-with-notes`.

```
retro: <n> answered in this task, <m> in <k> tasks of the home
category       mode    task       cumulative  last-10 misses  proposal
spec           shadow  3/3 100%   3/3 100%    0               - (3 of 15)
...                                                            one row per category of verdict.STOPS
disagreements:
  JV-nnn <stop> <target> · <verdict> · <user_note>               this task's, in order; `disagreements: none` without any
```

- `mode` is the category's in `autonomy.yaml` (or its example); `task` and `cumulative` are `<agreed>/<answered> <percent>`, `0/0 -` with none; `last-10 misses` counts the misses among the category's last 10 cumulative answers.
- `proposal` comes from `autonomy.meets()` (docs/autonomy.md): a `shadow` category that meets the threshold shows `leave shadow`, else `- (<answered> of 15)`; an `auto` category that meets it shows `-`, else `back to shadow`.
- With no `judge.yaml` in the task, or no answered entry in it, the only line is `retro: no judged stops in this task`.
- Another task's `judge.yaml` that is not valid YAML is left out with `WARNING: <path> left out: <reason>`, printed first; this task's own stops it, as every command does.
- An invalid `autonomy.yaml` prints `ERROR: <the faults>`, as `task.py autonomy` does, and exits 1. Otherwise exit 0.

## write, remove and restore

The three commands live in `scripts/closing.py`, which `close.py` loads by file path as `task_closing`. Each refusal prints one `ERROR: <reason>` line per reason and exits 1, writing nothing.

`close.py <task> write` refuses when `git status --porcelain -uall` lists any path in the task folder (ignored files do not count), when the closed folder lacks `manifest.yaml` or `files.zip`, when a pending item is open (`P-n is open`), or when `closed.md` already exists. The commit it reads (`HEAD`) is then the one that holds the whole folder. It writes two files into the closed folder, and a third when the task has a `judge.yaml`, and prints their paths:

- `closed.md`:
  - The header: `# <id> <title>`, then `link` (`none` when the README has none), `repos` as `<name> (<branch> -> <target>)` in README order (`target` defaults to `main`), the distinct `pr:` of the features in id order (one PR shared by several features is listed once), `start` (the date in the id), `end` (today), `duration` in days, `sessions` (the distinct `session` of the journal notes in first-use order, `none` when no note has one), and `restore: <HEAD short sha>`; an abandoned task adds `abandoned: <date> · <first sentence of abandoned_why>` after the PRs.
  - `## Summary` and `## Lessons`, each holding the line `TODO` for the agent to replace; `remove` refuses while one is left.
  - `## Timeline`: one `### <date>` per day, in date order. Under it, `- J-nnn <type>: <first sentence>` for each journal note whose type is `start`, `decision`, `consolidate`, `plan`, `spike`, `spec`, `build`, `validation`, `review`, `outbound`, `pr`, `merge`, `finish`, `abandon` or `correction`, in journal order. The type is free text, so the older names map to these and the line shows the mapped one: `created` → `start`, `decided` and `decide` → `decision`, `consolidated` → `consolidate`, `planned` → `plan`, `built` → `build`, `validated`, `validate` and `validation-run` → `validation`, `reviewed` → `review`; any other type (`note`, `progress`) is left out. Then comes `- merge: <repo> merged into <target>` for each README repo whose `merged` falls on that day. The first sentence ends at the first `. `, with whitespace folded to one line; a longer one is cut at 120 characters with `...`. With nothing to list, the section stays empty.
  - `## Restore`: the `restore` command, with the closed folder's path from the home's root.
- `follow-ups.yaml`: every `FU-n` with `status: open`, id, fields and values unchanged; `[]` when none. The ended ones stay in the history the `restore:` commit holds.
- `judge.yaml`: a byte-for-byte copy of the task's, when it has one, so the retros of later tasks still count its answers once the task folder is removed.

`close.py <task> remove` refuses when `closed.md`, `manifest.yaml` or `files.zip` is missing. Then it lists every other reason at once: `closed.md` has a `TODO` line; the closed folder has an uncommitted or untracked path other than `files.zip` (which the home ignores); the task folder has one; `closed.md` has no `restore:` line, or the task folder at `HEAD` differs from the `restore:` commit (`git diff --quiet <sha> HEAD -- <task>`), so `restore` would not bring all of it back (`<task> changed since the restore commit <sha>, ...`: a note committed after `write`); and, for each kept manifest entry, `files.zip` lacks it (`files.zip: <entry> missing`) or holds it with another SHA-256 (`files.zip: <entry> sha256 mismatch`), or `files.zip` is not a zip at all (`files.zip: not a zip file`). With none, from the task folder's parent it runs `git rm -r -q -- <task>` and `git commit -q -m "docs(<slug>): remove the closed task folder" -- <task>`, so nothing else staged goes into that commit, deletes what git left (the ignored files) and prints `removed <task> in <sha>`. `<slug>` is the folder name without its `YYYY-MM-DD-HHMM-` prefix.

`close.py <closed-folder> restore` takes the closed folder, `closed/<task>/`, and brings the task back to `../../<task>`. It refuses when `closed.md` is missing or has no `- **restore:** <sha>` line, when the task folder exists, when `manifest.yaml` or `files.zip` is missing, and on the same `files.zip` lines as `remove`, all checked before anything is written. Then it runs `git checkout <sha> -- <task>` from the task folder's parent, which brings back every tracked file (and stages it), extracts each manifest path not dropped from its entry, and prints `restored <task> from <sha>; <n> files extracted`. It commits nothing and leaves the closed folder in place.

## open items

`close.py [--home DIR] --open-items` and `close.py [--home DIR] --close-item <task> <id> [--status done|dropped]` work on every closed folder of the home, not on one task; they live in `scripts/closing.py` (`open_items`, `close_item`). The home is `--home` when given, else `home` of the skill's `config.yaml` with `~` expanded; with neither, `ERROR: no home; set home in config.yaml or pass --home` and exit 2. Exactly one of a command, `--open-items` and `--close-item` is accepted.

`--open-items` reads `pending.yaml` and `follow-ups.yaml` of each `<home>/tasks/<repo>/closed/<task>/` (a missing file counts as empty; only a folder closed before `write` refused open pending items has a `pending.yaml`) and keeps the rows with `status: open`. It prints a `<repo>` line, then for each task an indented `<task>` line and, indented again, `P-n <action> (with: <who>, ...)` or `FU-n <text>`, pending items first; repos and tasks in name order, those with nothing open left out. With nothing open it prints `open items: none`. Exit 0. A file that is not valid YAML stops it with `<path> is not valid YAML: <reason>` and exit 1, as every command does.

`--close-item` finds the closed folder whose name is `<task>` or ends in `-<task>` under `<home>/tasks/*/closed/`, then runs the edit of `task.py close` (`commands.cmd_close`, which finds the file by the id's prefix) on `pending.yaml` for a `P-n` or `follow-ups.yaml` for an `FU-n`: `status` (default `done`) and `closed: <today>`, every other line kept. It prints `<id> <status>` and commits nothing. Each refusal prints one `ERROR:` line and exits 1, writing nothing: `no closed task matches <task>`, `<task> matches more than one closed task: <paths>`, `<id> is neither a P-n nor an FU-n`, `<id> is not defined in <file>` (the file missing included), `<id> is already <status>`.
