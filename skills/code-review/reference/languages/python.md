# Python baseline

Idioms a linter does not settle, applied only when no Python standards file was found (`reference/standards-lookup.md`). Each is a judgement call, at most `should-fix`; skip any the repo's linter config already enforces.

- **Paths**: `pathlib.Path` for building, joining and reading paths, not string concatenation or `os.path` chains.
- **Resources**: files, locks and connections opened in a `with` block, never left to the garbage collector.
- **Text files**: `encoding=` given on every `open`, `read_text` and `write_text`; the platform default differs between machines.
- **Errors**: catch the narrowest exception that can happen there; no bare `except:` or `except Exception: pass` that hides a bug. Re-raise with `raise ... from err` when wrapping.
- **Subprocess**: a list of arguments, not `shell=True` with a built string; `check=True` or an explicit look at the return code.
- **Defaults**: no mutable default argument (`def f(x=[])`); use `None` and build it inside.
- **Data**: a `dataclass` or `NamedTuple` when the same dict keys travel together through several functions.
- **Iteration**: `enumerate`, `zip`, comprehensions and `any`/`all` instead of index loops and flag variables.
- **Strings**: f-strings for formatting; `str.join` to build a string in a loop.
- **Entry point**: work under `if __name__ == "__main__":` or a `main()`, nothing heavy at import time.
- **Typing**: type hints on public functions when the module already uses them; one style per module.
