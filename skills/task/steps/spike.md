# spike

Runs when a spike blocks the next feature, or on `spike [V-nn]`.

1. Pick the spike from **Spikes** in `status.py`. Say where it runs and what it needs (environment, snapshot, files). Ask before anything that touches a shared environment (**outbound** format).
2. When the user can run it here, run its `how` step by step and record the output. When it needs someone else or an environment out of reach, add a `P-n` to `pending.yaml` with the steps, and work on features the spike does not block.
3. Record it with `task.py validate V-nn --status passed|failed --evidence E --attach f`. `passed` when it answered the question, `failed` when it was inconclusive (say what to change and run again).
4. Settle each decision in `decides` with `task.py decide` (`--why` citing the spike), or `supersede` it when the evidence points elsewhere. Create the child decisions the answer opens, and update the feature's goal in `roadmap.yaml` when the path changed.
5. `task.py journal`, commit. Continue with **decide** when children opened, else with the SPEC of the unblocked feature.
