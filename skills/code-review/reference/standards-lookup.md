# Standards lookup

The lookup that every review needing the project's standards names in its **Needs** line. Run it once per review call, however many reviews need it.

## 1. Repo documents

Search the repo for every file that documents how code is written: `CLAUDE.md` and `AGENTS.md` (root and the folders the diff touches), `CONTRIBUTING.md`, `CODING_STANDARDS.md`, style docs under `docs/`. When `CODING_STANDARDS.md` or `CONTRIBUTING.md` exists, it must be on the list.

## 2. Language standards

List the languages of the files in the diff, by extension (`.py` Python, `.sh` and `.bash` Bash, ...). For each, look for a **language standards file**: a file that an instruction file points to as the standard for that language ("before writing Python, read `standards/python.md`"). Read the pointers in:

- the repo documents of section 1;
- the `CLAUDE.md` / `AGENTS.md` files already loaded in this session as instructions (the user's own, and those of the folders above the working directory), even when they sit outside the repo.

Resolve each pointer from the folder of the file that names it, and keep it only when the file exists. A repo pointer and a session pointer for the same language both count.

## 3. Baselines

For each language of the diff with no language standards file, take `reference/languages/<lang>.md` (lowercase: `python.md`, `bash.md`) when it exists. A language with neither has no baseline. A language standards file always wins over the baseline: when one is found, the baseline is not used.

## Result

| Name | Holds |
|---|---|
| **standards files** | the repo documents (section 1) and every language standards file (section 2), as paths |
| **baselines** | the baseline files of section 3, as paths, each with its language |

Each review's **Gets** line says which of the two it receives.
