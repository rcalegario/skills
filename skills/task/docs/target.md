# Target

For maintainers: what the `task` scripts do on their own. Agents follow `../SKILL.md`; this file explains the behaviour behind it.

`status.py` and `task.py` take a target as their first argument and resolve it with `target.py` (`resolve`). The home is `home` of the skill's `config.yaml` (`home_dir`, which `close.py` also uses). The first form that applies wins:

| Target | Resolves to |
|---|---|
| an existing path (absolute or relative, either slash), or none (the current folder) | the nearest folder upward holding `acs.yaml`, stopping at the home or the drive root |
| `@<path>` | that path from the home, as above |
| an Aha URL whose last segment is a record id (`.../ABC-74-1`, a query or fragment allowed) | the slug of the id in lowercase, as below |
| a slug (`[\w.-]+`) | the folder `<home>/tasks/<repo>/<YYYY-MM-DD-HHMM>-<slug>` holding `acs.yaml`, case ignored |

When the target is not the folder itself, the report prints `Task: <folder from the home>` under the Step line, then `Focus: <kind> [<id>]` when the path points inside the task. `--json` carries `target: {folder, focus}`, `focus` being `{kind, id}` or `null`. A target that sets no focus gets one from an item id its `--text` names (`with_focus`, see `route.md`).

| Path inside the task | Focus |
|---|---|
| `.specs/features/<F>/…` | `feature <F>` |
| `.specs/roadmap.yaml` | `roadmap` |
| `decisions/D-nn-*` | `decision D-nn` |
| `validations/V-nn-*` | `validation V-nn` |
| `pending.yaml` | `pending` |
| `follow-ups.yaml` | `follow-ups` |
| `repos/<repo>/…` | `repo <repo>` |
| any other path | `file <path from the task>` |

A target that names no single task exits 2 with its line, and `task.py` writes nothing:

| Case | Lines |
|---|---|
| a slug naming two or more task folders | `ERROR: <slug> names <n> tasks:`, then `- <folder>` each |
| a slug naming only `<home>/tasks/<repo>/closed/<stamp>-<slug>` | `Closed: <folder> - restore with close.py <folder> restore` |
| a slug with near misses among the open tasks' slugs: edit distance at most 2 (`lib/text.distance`), the same number of `-` words with one changed, or the only slug it begins; for an Aha-shaped slug (`<letter>[<letters or digits>]-<n>[-<m>]`) only those with the same numbers; never for an Aha URL | `Did you mean <a>, <b> or <c>?`, closest first |
| an existing file or folder in no task (no target: the current folder) | `Target: not a task - file <path>` or `- folder <path>`, from the home with `/` when inside it, else absolute with `/` |
| an Aha URL or an Aha-shaped slug, with no task and no near miss | `Target: not a task - Aha record <ID>`, the id in upper case |
| any other slug, and any slug without a home | `Target: not a task - slug <slug>` |
| a missing path that is not a slug | `Target: not a task - path <path>` |
