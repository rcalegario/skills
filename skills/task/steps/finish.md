# finish

After the PR is merged: for each repo in the README, offer (**outbound** format) `git -C <origin> worktree remove <task>/repos/<repo>` and `git -C <origin> branch -d <branch>`. Clear `worktree` in the README header, journal, commit. The task folder stays in the home.
