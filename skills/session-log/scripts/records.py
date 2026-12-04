"""What a human typed in a session log: prompts and typed /commands, as extract and report read them."""
import re

# User text that the harness wrote, not the human: command output and interruption notes.
INTERRUPTED = "[Request interrupted"
NOT_TYPED = ("<local-command-stdout>", "<local-command-stderr>", "<bash-stdout>", "<bash-stderr>", INTERRUPTED)

COMMAND_NAME = re.compile(r"<command-name>/?([^<]+)</command-name>")
COMMAND_ARGS = re.compile(r"<command-args>(.*?)</command-args>", re.S)
SKILL_BODY = "Base directory for this skill"


def user_text(rec: dict) -> str | None:
    """The text of a user record; None when it holds a tool result."""
    content = (rec.get("message") or {}).get("content")
    if isinstance(content, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
            return None
        content = "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return content if isinstance(content, str) else None


def prompt_text(rec: dict) -> str | None:
    """The text of a user record a human typed or pasted, else None: harness notes, compact summaries,
    tool results and subagent hand-backs are not. The harness output in NOT_TYPED passes, for callers
    to count apart."""
    if rec.get("type") != "user" or rec.get("isMeta") or rec.get("isCompactSummary"):
        return None
    if (rec.get("origin") or {}).get("kind", "human") != "human":
        return None
    text = user_text(rec)
    return text if text and text.strip() else None


def is_human(rec: dict) -> bool:
    text = prompt_text(rec)
    return bool(text) and not text.startswith(NOT_TYPED)


def command_name(text: str) -> str | None:
    """The name of a typed /command, or None when the text is not one."""
    m = COMMAND_NAME.search(text)
    return m.group(1).strip() if m else None


def typed_commands(records: list[dict]) -> list[dict]:
    """Each typed /command: {index, name, args, skill, text}, index its place in records. A skill command is the
    one whose next user record is the skill's body, which the harness adds as a meta record; built-ins have none."""
    users = [i for i, r in enumerate(records) if r.get("type") == "user"]
    out = []
    for n, i in enumerate(users):
        text = prompt_text(records[i])
        name = command_name(text or "")
        if not name:
            continue
        nxt = records[users[n + 1]] if n + 1 < len(users) else {}
        args = COMMAND_ARGS.search(text)
        out.append({"index": i, "name": name, "args": args.group(1) if args else "", "text": text,
                    "skill": bool(nxt.get("isMeta")) and (user_text(nxt) or "").startswith(SKILL_BODY)})
    return out
