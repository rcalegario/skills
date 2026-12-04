# feedback

Runs for comments on an open PR, a base that moved and failing CI: `/task <slug> feedback`, `Route: feedback`, the `merge` step finding any of them, or a prompt that brings them mid-session. The comments are read and fixed with the global `gh-address-comments` skill (its `SKILL.md`; scripts in `~/.claude/skills/gh-address-comments/scripts/`), and recorded as `/flow` findings. Every `flow.py` call takes `--root <worktree> --specs <task>/.specs`.

1. **Pick the PR.** The one the text names (`#42`, a `/pull/42` link); with none, every open PR in a feature's `pr:` (`gh pr view <url> --json state`). Each PR is its own round.
2. **Read**, from the PR's worktree:
   - the threads: `python ~/.claude/skills/gh-address-comments/scripts/fetch_comments.py --pr <n>`;
   - the base: `gh pr view <n> --json baseRefName,mergeable,mergeStateStatus` (`BEHIND` or `DIRTY` means the base moved);
   - the CI: `gh pr checks <n>`, and for each failing check `gh run view <run-id> --log-failed`.

   Nothing open, nothing behind and nothing failing: say so and stop.
3. **Record the round** in a fix-up feature: `flow.py new <F-id>-pr<n>-comments --title "PR #<n> comments" --size S --repo <repo> --stage-reviews`, `<F-id>` being the PR's last feature in roadmap order (a later round on the same PR is `<F-id>-pr<n>-comments-2`, then `-3`), then `flow.py approve <F-id>-pr<n>-comments spec` with no tasks. Then one finding per item:
   - each comment, thread or review body: `flow.py finding <round> --text T --source pr-comment --comment-id <id> [--file --line --hunk]`, the id being the number at the end of its `url` (`#discussion_r<id>`, `#issuecomment-<id>`, `#pullrequestreview-<id>`);
   - each failing check: `flow.py finding <round> --text "<check>: <cause from the log>" --source ci`.

   A base that moved is no finding: it is updated in step 5.
4. **Triage.** Show every finding of the round in the **review** format, each with the action `gh-address-comments` would propose (fix, reply only, skip) as its outcome, and wait. On the answer: `finding <round> R-n --action fix --task T<n>` after adding that task to the round's `feature.yaml` (`check`), or `--action wontfix --reason R` for a reply or a skip.
5. **Fix and update the base**, locally: each fix task through `/flow` BUILD (`steps/build.md`), one commit each, following the repo's commit rules. When the base moved, bring it in as the repo documents (rebase or merge; fallback `<skill-dir>/fallback/contributing.md`), then run the suite.
6. **Send**, each behind its own **outbound** stop: the push (`--force-with-lease` after a rebase), then the replies and resolves of `gh-address-comments` step 4 (`thread_action.py`, `gh pr comment --body-file`), each draft shown in full. A reply explains in words, with no task ids.
7. **Close the round**: `flow.py review <round>`, `set <round> AC1 pass` once every fix is `verifying` and the suite is green, then `flow.py finish <round>`. Its CLOSE runs no stage review: the comments are its review. End with one `task.py <task> journal --type review --text "<PR #n: what was fixed, replied, updated>" --commit`.

A prompt that brings new comments while a round is open adds them to the same round (step 3 on), before its `finish`.
