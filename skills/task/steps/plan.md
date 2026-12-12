# plan and build

1. Run `status.py --gate plan`. Open decisions block: go back to **decide**. Proposed decisions pass, and are listed under the Assumptions of the roadmap stop.
2. **Reread** the active decisions and the requirements of `acs.yaml` together, before drafting anything: look for two that contradict each other, and for a requirement no decision settles in full. Each one found goes under the **Blockers** of the roadmap stop, with no file and no stop of its own. Record the user's answer as a decision (`task.py new decision` and `task.py decide`, or `task.py supersede` when it changes one) before `flow.py roadmap --approve`.
3. Read `~/.claude/skills/flow/SKILL.md` (the router) and follow its `steps/roadmap.md` here, and its `steps/spec.md` in each feature's own session, with the specs inside the task folder (`spec.md` and `feature.yaml` per feature): every `flow.py` call takes `--root <worktree> --specs <task>/.specs`.
4. Milestones come from the active decisions and the validations that prove them; the order of the work is born in `roadmap.yaml`. A feature's `spec.md` cites the decisions and context it builds on, words first and the id in parentheses (`the CSV quoting rule (D-23)`), instead of restating them. Create each feature with `flow.py new <id> --title T --size S|M|L --roadmap F1.1 --repo <repo> --decisions D-23,D-24 --validations V-01,V-08`, which writes its `feature.yaml` with a `repo:` (a name from the README's `repos:`) and a `story:` block naming the decisions it implements and the validations that prove it.

   A roadmap feature whose decision waits on a spike names it in `decisions:` in `roadmap.yaml`, so the gate holds it before its spec exists. Its goal states the outcome; the path comes from the spike.

5. Before the SPEC of each feature, run `status.py --gate spec --feature <id>`. A failure on a spike sends the task to **spike**; other features may be spec'd and built meanwhile.
6. Validations that need a real environment (a VM, a clone, a sibling story) stay in `validations/` and are not `/flow` tasks.
7. **End of the plan session.** After `flow.py roadmap --approve`, journal and commit, then print the command `status.py <task> --next` gives and tell the user to open a new session with it (`/clear`, then the command). End the session there, without starting the first feature's spec.

Build each feature with `/flow` BUILD (`steps/build.md`), with the same `--root` and `--specs`, after `status.py --gate spec --feature <id>` passes. Run `task.py journal` for each feature that reaches `done`, and commit the task folder.

An improvement that comes up in the build and is out of the task's scope does not go to the feature's `deferred`: propose a follow-up for it and, on a yes, record it with `task.py new follow-up`.

## Where to open Claude for the build

- **In the home**, naming the task (`/task <slug>`): for decide, consolidate, plan and review, or to see every task.
- **In a worktree**, for the build when the repo's hooks and settings matter: `cd <task>/repos/<repo> && claude --add-dir ../..` (or `/add-dir ../..` mid-session). The home's `CLAUDE.md` loads on its own from the parent folders; `--add-dir` lets you edit the task folder.

Either way `/task <slug>` resumes the same way, and task-folder commits go to the home through `task.py --commit`.
