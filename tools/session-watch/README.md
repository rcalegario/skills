# session-watch

A Claude Code mod that tells you, inside the session you are in, when another `claude agents` session changes status, so you know when to go back to the agents home.

- A toast on each change of another session to a state other than `working`: `⚑ fix-login: working → blocked`, `⚑ docs: new → done`.
- A status line entry while any session waits for you: `⚑ 2 sessions waiting`.

It polls `<config>/jobs/*/state.json` every 5 seconds (`<config>` is `CLAUDE_CONFIG_DIR`, else `~/.claude`) and skips its own session. That file is Claude Code's internal state, not a documented API, so a future version may change it.

## Install

Add the folder to `CLAUDE_CODE_PLUGIN_DIRS` in the `env` block of `~/.claude/settings.json`; every session started after that loads it (and reloads it when a file changes):

```json
"env": { "CLAUDE_CODE_PLUGIN_DIRS": "~/Projects/skills/tools/session-watch" }
```

The variable takes several folders; keep any already there (separated by `:`, or `;` on Windows).

To try it once: `claude --plugin-dir ~/Projects/skills/tools/session-watch`.

## Test

`test.cmd` validates the mod and runs `hooks/register.test.ts` with `claude plugin test`.
