# start

Runs when `/task <slug>` finds no task folder.

## The home and the folder

When the home folder does not exist yet, propose creating it and, on a yes: `git init`, a `CLAUDE.md` holding the line `- Tasks: format in <skill-dir>/reference/format.md; status with python3 <skill-dir>/scripts/status.py <task>; where an id is defined with --find <id>.` (with this skill's real path for `<skill-dir>`), and a `.gitignore` with `tasks/*/repos/` and `tasks/*/*/repos/` so the worktrees stay out of the home's history.

The task folder is `<home>/tasks/<main-repo>/<YYYY-MM-DD-HHMM>-<slug>/`:

- **Main repo**: every task has exactly one, the repo that holds most of the change (`home` when the work is docs or catalog). Its name is the first folder level, so `tasks/<repo>/` lists that repo's tasks.
- **Date and time**: the moment `start` created the folder, local time, fixed from then on. The slug is kebab-case (`export-csv`); the branch uses the slug without the date.

## Steps

1. **Read the base.** When `/task` came without a base text, ask whether there is one: an issue, a ticket pasted or linked, a note, a draft. Read it whole, comments included (they often carry what the description lacks). Then invoke the `grilling` skill (under any plugin prefix, e.g. `<plugin>:grilling`) on it until the problem, who it serves, what stays out, and the outcomes that make it done are settled. When the base text has acceptance criteria, they are the outcomes; grill the gaps.
2. **Repos.** Ask which repos the work changes, proposing the most likely ones, and which is the main one. Create `<task>` now with the current date and time (`date +%Y-%m-%d-%H%M`) under the main repo's folder. For each repo, create a worktree inside the task folder: `git -C <origin> worktree add <task>/repos/<repo> -b <branch>`, with the branch named by the repo's convention, else by `<skill-dir>/fallback/contributing.md`. For a repo whose checkout is large (hundreds of MB), propose `git sparse-checkout set <dirs>` on the worktree, with only the folders the work touches. Read each repo's `AGENTS.md` / `CLAUDE.md` now: they do not load on their own from here.
3. **Folder.** Write `README.md` from its template (the base text verbatim, with its link; the problem, who it serves, what stays out). `acs.yaml`, `pending.yaml` and `journal.yaml` start as `[]` (their templates only show the shape); then `task.py journal` writes J-001. Fill `repos:` in the README header, with `main: true` on the main repo.
4. **Facts.** Read the code the work touches and write `context/now.md` with code `NOW`: facts only, each section with an id, the current flow or structure drawn where it is the point (call tree, file tree, Mermaid).
5. **Items.** Propose, in one message (**plan** format), the split of every outcome from step 1 (written as `AC-n`; anything beyond the base text as `X-n`) into requirements, with a first root decision for each. Only after the user confirms the split, write in this order:
   1. `acs.yaml` by hand: the items and their requirements, with no `decision` or `validations`.
   2. Each root decision with `task.py new decision ... --requirement AC-1.1,AC-2.1`, naming every requirement it roots, and `--discuss-with` as in **decide**. A root stays `open`, unless you already recommend an option: then it gets `task.py decide --proposed` and its options by hand, as in **decide**.
   3. Each validation with `task.py new validation ... --requirement AC-1.1,AC-2.1`, naming every requirement it proves.
   4. `task.py sync`.

   Until the last validation is written, each command's check fails on the requirements still missing one: that is expected.
6. `task.py journal` for the split, run `status.py`, commit, and continue with **decide**.

Done when `status.py` has no failures and every requirement has a root decision and a validation.
