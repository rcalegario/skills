# Setup

Steps for a fresh clone or a new machine. Each one can run again on a machine already set up.

1. Clone to `~/Projects/skills` (the links below assume it):

   ```sh
   git clone https://github.com/rcalegario/skills ~/Projects/skills
   ```

2. Link each skill into Claude (run it again after adding a folder to `skills/`):

   ```sh
   mkdir -p ~/.claude/skills
   for d in ~/Projects/skills/skills/*/; do n=$(basename "$d"); ln -sfn "${d%/}" ~/.claude/skills/"$n"; done
   ```

   Then link each skill's `agents/` folder as `~/.claude/agents/<skill>`, where Claude Code finds its agents (run it again after adding an `agents/` folder to a skill):

   ```sh
   mkdir -p ~/.claude/agents
   for d in ~/Projects/skills/skills/*/agents/; do n=$(basename "${d%/agents/}"); ln -sfn "${d%/}" ~/.claude/agents/"$n"; done
   ```

   On Windows, a link to a file needs admin rights, and Git Bash's `ln -s` copies instead: link the folders as junctions from PowerShell:

   ```powershell
   New-Item -ItemType Directory -Force ~/.claude/agents
   Get-ChildItem ~/Projects/skills/skills/*/agents -Directory | ForEach-Object { New-Item -ItemType Junction -Force -Path "$HOME/.claude/agents/$($_.Parent.Name)" -Target $_.FullName }
   ```

   Then link the output styles (run it again after adding a file to `output-styles/`), restart Claude Code, and pick one with `/output-style <name>`:

   ```sh
   mkdir -p ~/.claude/output-styles
   for f in ~/Projects/skills/output-styles/*.md; do ln -sfn "$f" ~/.claude/output-styles/; done
   ```

   On Windows, link the whole folder as a junction from PowerShell instead (no rerun needed after adding a style):

   ```powershell
   New-Item -ItemType Junction -Force -Path ~/.claude/output-styles -Target ~/Projects/skills/output-styles
   ```

3. Create the personal settings of `task` and `idea-triage` (gitignored; edit `home` if your home repo is elsewhere):

   ```sh
   cp -n ~/Projects/skills/skills/task/config.example.yaml ~/Projects/skills/skills/task/config.yaml
   cp -n ~/Projects/skills/skills/idea-triage/config.example.yaml ~/Projects/skills/skills/idea-triage/config.yaml
   ```

4. Create the personal settings of `retro-report` (gitignored; edit `retros` and `projects` if your retros and projects are elsewhere):

   ```sh
   cp -n ~/Projects/skills/skills/retro-report/config.example.yaml ~/Projects/skills/skills/retro-report/config.yaml
   ```

5. Create the personal settings of `session-log` (gitignored; edit `out` if the session files go elsewhere):

   ```sh
   cp -n ~/Projects/skills/skills/session-log/config.example.yaml ~/Projects/skills/skills/session-log/config.yaml
   ```

6. Show the `retro-report` band, which offers a retro on today's sessions the triage (step 7) judged worth one and no retro has read yet, the first of them per press: add the skill's mod to the `env` block of `~/.claude/settings.json`, so every session loads it (and reloads it when a file changes):

   ```json
   "env": { "CLAUDE_CODE_PLUGIN_DIRS": "~/.claude/skills/retro-report/mod" }
   ```

   The variable takes several folders separated by `:`; keep any already there.

7. Write each session's `session-log` file when the session ends, and let `retro-report` judge whether it is worth a retro: add a SessionEnd hook to the `hooks` block of `~/.claude/settings.json`. It needs `python3` with PyYAML, and never fails the exit. Hooks of one event run in parallel, so the triage is piped after the extract in one command, which hands it the file it wrote. The `timeout` lifts the 1.5-second budget that SessionEnd hooks share by default, so a long log is not cut off:

   ```json
   "hooks": {
     "SessionEnd": [{"hooks": [{"type": "command", "command": "python3 ~/.claude/skills/session-log/scripts/sessions.py extract --hook --print-path | python3 ~/.claude/skills/retro-report/scripts/retro.py triage --hook", "timeout": 10}]}]
   }
   ```

   Without `retro-report`, keep only `python3 ~/.claude/skills/session-log/scripts/sessions.py extract --hook`. The triage needs the `triage` block of `retro-report`'s `config.yaml` (step 4 copies it from `config.example.yaml`; add it to a config copied before). It records `worth` or `skip`, with the rules that fired, in `<retros>/triage/<YYYY-MM-DD>-triage.yaml`: `skip` for a retro session (it started with `/retro-report`) or one below `triage.min_calls`, `worth` when any rule in `triage.limits` reaches its limit; only sessions of the configured `projects` are judged.

   Keep any `SessionEnd` hooks already there, as other entries of the list.

8. Enable the commit and merge hooks. They run through the [pre-commit](https://pre-commit.com) framework, configured in `.pre-commit-config.yaml`. On every commit it checks `skills.yaml`, runs the tests of the repo scripts, of each skill a commit touches (each skill's command is its `test:` in `skills.yaml`) and of each tool under `tools/` (its `test.cmd`), and lints the staged Python (ruff) and shell scripts (shellcheck), on the content being committed (the framework sets unstaged changes aside meanwhile). On every merge into `custom` or `main` (git's `pre-merge-commit` hook) it runs those checks again on the files the merge brings, plus the text hygiene hooks: trailing whitespace, end of file, YAML syntax, LF line endings, merge conflict markers and large files. It needs [uv](https://docs.astral.sh/uv/), `python3` and the `claude` CLI. Install the framework, clear the `core.hooksPath` an older clone set (`pre-commit install` refuses while it is set), and install the hooks; `pre-commit install` writes both, in `.git/hooks`, so they cover every worktree of the clone. A clone that ran it before the merge hook existed runs it again:

   ```sh
   uv tool install pre-commit --with pre-commit-uv
   git -C ~/Projects/skills config --unset core.hooksPath
   (cd ~/Projects/skills && pre-commit install)
   ```

   `git config --unset` exits 5 when the key is not set; that is fine.

   When the merge hook refuses, the merge stops with "Not committing merge": run `git merge --abort`, fix the files on the branch in a `style` commit, and merge again, so a merge commit never carries a change of its own. Git skips the merge hook on a fast-forward (merge with `--no-ff`) and on a merge finished with `git commit` after a conflict; then run the merge checks by hand:

   ```sh
   # before a merge that may fast-forward, on the branch: every file the branch brings
   pre-commit run --hook-stage manual --from-ref <target> --to-ref HEAD
   # after a merge finished with git commit after a conflict, on the target: the merge commit, resolution included
   pre-commit run --hook-stage manual --from-ref HEAD^1 --to-ref HEAD
   ```

   The second form is only for a merge commit: after a fast-forward, `HEAD^1` is the branch's previous commit, so it would check only the last commit.

The six skills are linked straight to this repo. If skills-manager ever lists one of them (`flow`, `task`, `idea-triage`, `retro-report`, `session-log`, `code-review`), remove it from the manager: it would replace the links with its own copy.
