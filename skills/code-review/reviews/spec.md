# Spec review

Does the code faithfully implement the originating spec or issue?

- **Heading**: `## Spec`.
- **Order**: 2.
- **Model**: `sonnet`.
- **Needs**: the spec, found as below.
- **Gets**: the path or fetched contents of that spec.
- **Skipped**: when the spec is missing. Its section shows "Spec skipped: no spec available".

## Finding the spec

Look for the originating spec, in this order, and stop at the first hit:

1. A path the caller passed (`/flow` passes the feature's `spec.md` and `feature.yaml`).
2. The current feature's `spec.md` and `feature.yaml` when the repo works with `/flow` (a `.specs/` folder).
3. Issue references in the commit messages (`#123`, `Closes #45`), read with `gh issue view` when the CLI is available.
4. A file under `docs/` or `specs/` whose name matches the branch name or the feature.

When nothing is found, ask the user where the spec is. If they say there is none, the spec is missing.

## Brief

"Report (a) requirements the spec asked for that are missing or partial, (b) behaviour in the diff that was not asked for, (c) requirements that look implemented but where the implementation looks wrong. Quote the spec line for each finding. Source `spec-review`. Under 400 words."
