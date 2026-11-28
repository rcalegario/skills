# roadmap.yaml

For whoever maintains `scripts/` (`roadmap.py`). The agent copies `templates/roadmap.yaml` and fills it (`steps/roadmap.md`); `flow.py roadmap` validates it, `roadmap --approve` stamps `approved`.

## Status

A roadmap feature's status is the `status` of the `feature.yaml` whose `roadmap:` names it (`planned` while none does); a milestone is `planned` (all its features planned), `done` (all done) or `building`. The script writes both into `roadmap.yaml` after every command that changes a feature. Each roadmap feature has at most one `feature.yaml`.

`task`'s scripts load `roadmap.py` by its file path for the same rule (see `CLAUDE.md`).
