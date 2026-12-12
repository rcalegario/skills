# ROADMAP

Runs when asked, or when no roadmap exists and the work spans several features.

1. Check the project has a `CLAUDE.md` or `AGENTS.md` stating its commands, folder structure, code style and boundaries (always / ask first / never). When it lacks one, offer to write it with `/init`. These hold for every feature, so specs never repeat them.
2. When the project docs name their own roadmap, work in that file under the project's rules and skip the roadmap script. Otherwise the roadmap is `.specs/roadmap.yaml`: copy `<skill-dir>/templates/roadmap.yaml` there and fill it.
3. Read the project's docs and code. Ask the user's decisions in rounds (**question** format): the goal, who it serves, constraints, what stays out. Milestones first, features second.
4. Draft **milestones** as outcomes (what becomes true) and, inside each, **features** as tracer bullets: thin vertical slices, each demoable on its own and sized to fit M or L. Give each feature its `blocked_by` (feature or milestone ids). Give every milestone but the last a `mergeable_alone`: one line on why its branch can merge into the target before the next milestone lands (additive, behind a flag, or no existing flow changed). A milestone that cannot merge alone joins the next milestone.
5. Run `flow.py roadmap` until it exits 0. Present the roadmap in the **plan** format, and stop.
6. After the user approves, run `flow.py roadmap --approve`.

The script writes the `status` of each feature and milestone into `roadmap.yaml` after every command that changes a feature, so never edit those `status` lines: they are overwritten. `flow.py roadmap` shows progress per milestone and the features ready to start.

Any change to the roadmap (a split at SIZE, a feature added or dropped) is proposed to the user (**plan** format) and written only after they approve.
