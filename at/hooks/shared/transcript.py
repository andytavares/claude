"""Read a session transcript. Shared by the Stop hooks."""

import json
import re

# The last line a skill prints in ship mode, before the user types /steward.
HAND_OFF = "Type /steward to start the watch."
# A watch turn starts from this prompt, typed by Claude Code, not the user.
TEND = re.compile(
    r"^/steward --tend\b|<command-name>/steward</command-name>\s*<command-args>--tend"
)


def entries_of(path):
    try:
        with open(path, encoding="utf-8") as transcript:
            lines = transcript.readlines()
    except OSError:
        return
    for line in lines:
        # Claude Code can still be writing the last line when a Stop hook reads it.
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and isinstance(entry.get("message"), dict):
            yield entry


def messages_of(path):
    yield from (entry["message"] for entry in entries_of(path))


def blocks_in(messages):
    for message in messages:
        content = message.get("content")
        if isinstance(content, list):
            yield from (block for block in content if isinstance(block, dict))


def blocks_of(path):
    yield from blocks_in(messages_of(path))


def current_turn(path):
    """The messages since the last prompt a person typed; all of them when none is marked."""
    entries = list(entries_of(path))
    starts = [
        i
        for i, entry in enumerate(entries)
        if (entry.get("origin") or {}).get("kind") == "human"
    ]
    return [entry["message"] for entry in entries[starts[-1] if starts else 0 :]]


EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}


def edited_files(transcript_path, root):
    """Repo-relative paths that an edit tool wrote in the current turn, in order."""
    found = []
    for block in blocks_in(current_turn(transcript_path)):
        args = block.get("input") or {}
        target = args.get("file_path") or args.get("notebook_path")
        if (
            block.get("type") != "tool_use"
            or block.get("name") not in EDIT_TOOLS
            or not target
        ):
            continue
        path = (root / target).resolve()
        if path.is_relative_to(root) and path.is_file():
            name = str(path.relative_to(root))
            found += [] if name in found else [name]
    return found


def text_of(content):
    if isinstance(content, str):
        return content
    return " ".join(part.get("text", "") for part in content if isinstance(part, dict))


def is_prompt(message):
    """A user message that starts a turn, not a tool result."""
    content = message.get("content")
    if message.get("role") != "user" or not content:
        return False
    return isinstance(content, str) or any(
        part.get("type") == "text" for part in content if isinstance(part, dict)
    )


def watch_turn(path):
    """True when the current turn started from a /steward --tend prompt."""
    prompts = [m for m in messages_of(path) if is_prompt(m)]
    return bool(prompts) and bool(TEND.search(text_of(prompts[-1]["content"]).strip()))


def handed_off(path):
    """True when the last reply ends with the ship-mode hand-off line."""
    replies = [m for m in messages_of(path) if m.get("role") == "assistant"]
    last = text_of(replies[-1].get("content") or "") if replies else ""
    return last.rstrip().endswith(HAND_OFF)
