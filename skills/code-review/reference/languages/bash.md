# Bash baseline

Idioms shellcheck does not settle, applied only when no Bash standards file was found (`reference/standards-lookup.md`). Each is a judgement call, at most `should-fix`; skip anything shellcheck already reports.

- **Strict mode**: a script starts with `set -euo pipefail` (or documents why not), and expects commands that may fail (`grep` with no match) with `|| true` or an `if`.
- **Functions**: logic lives in functions with `local` variables, called from one `main "$@"` at the end.
- **Arguments**: options parsed in one place (`while`/`case` or `getopts`), with a `usage` function and a non-zero exit on a bad call.
- **Errors**: messages go to stderr (`>&2`) and the script exits non-zero; no silent `exit 0` after a failure.
- **Temporary files**: created with `mktemp` and removed by a `trap ... EXIT`.
- **Tests**: `[[ ... ]]` for conditions, `(( ... ))` for arithmetic; no `expr` or backticks.
- **Processes**: no `cat file | cmd` or a pipe stage that a builtin or one tool's flag does; no loop that starts a process per line when one command can take them all.
- **Constants**: values used more than once, and every path, set once at the top as `readonly`.
- **Portability**: GNU-only flags (`sed -i`, `readlink -f`, `date -d`) only when the script states the platforms it runs on.
