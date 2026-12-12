# roadmap.yaml

For whoever maintains `scripts/` (`roadmap.py`). The agent copies `templates/roadmap.yaml` and fills it (`steps/roadmap.md`); `flow.py roadmap` validates it, `roadmap --approve` stamps `approved`.

## Milestones

A milestone may carry `mergeable_alone`: why its branch can merge into the target before the next milestone (`steps/roadmap.md` asks it of every milestone but the last). It is optional, so a roadmap without it stays valid; when present it must be a non-empty string, or `validate_roadmap` fails it. `task`'s `step.py` opens a PR when such a milestone ends.

## Status

A roadmap feature's status is the `status` of the `feature.yaml` whose `roadmap:` names it (`planned` while none does); a milestone is `planned` (all its features planned), `done` (all done) or `building`. The script writes both into `roadmap.yaml` after every command that changes a feature. Each roadmap feature has at most one `feature.yaml`.

A feature is ready to start when it is `planned` and every feature its `blocked_by` names (a milestone stands for its features) is `done`. `ready()` holds that rule, for the "Ready to start" line of `flow.py roadmap` and for `task`'s `status.py --next`.

`task`'s scripts load `roadmap.py` by its file path for the same rule (see `CLAUDE.md`).
