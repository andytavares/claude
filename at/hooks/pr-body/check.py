#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
"""PreToolUse hook: block a PR body that hands verification to the user or hides what was not verified."""

import json
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
from shell import mask_quoted

PR_WRITE = re.compile(
    r"(?:^|[;&|(\s])(?:gh\s+pr\s+(?:create|edit)|glab\s+mr\s+(?:create|update))\b"
)
BODY_FLAG = re.compile(r"\s(?:--body|-b|--description|-d)(?:[=\s]|$)")
BODY_FILE_FLAGS = ("--body-file", "-F")
UNCHECKED = re.compile(r"(?:^|\s)(?:[-*+]|\d+\.)\s+\[ \]\s+([^\n]*)")
FULL_LABEL = "[UNVERIFIED INFORMATION]"
MERGE_DANGER = re.compile(r"Merge danger:([^\n]*)")
BREAKING_VERDICT = re.compile(r"BREAKING|[Nn]ot breaking")
# Text in inline code names a label or step; it does not use one.
INLINE_CODE = re.compile(r"`[^`\n]*`")
REVIEWER_NOTES = "## Reviewer notes"
TICKET_LINE = re.compile(r"^(?:Fixes|Part Of):")
SENTENCE_END = re.compile(r"[.!?]+(?=\s|$)")
TOP_BULLET = re.compile(r"^[-*+]\s", re.MULTILINE)
MAX_SENTENCES = 3
MAX_BULLETS = 6


def body_file(command):
    try:
        words = shlex.split(command)
    except ValueError:
        return None
    for index, word in enumerate(words[:-1]):
        if word in BODY_FILE_FLAGS:
            return words[index + 1]
    for word in words:
        if word.startswith("--body-file="):
            return word.split("=", 1)[1]
    return None


def pr_body(command):
    """The PR body this command writes, or None when it writes no body."""
    code = mask_quoted(command)
    if not PR_WRITE.search(code):
        return None
    path = body_file(command)
    if path:
        file = Path(path)
        return file.read_text() if file.is_file() else None
    return command if BODY_FLAG.search(code) else None


def body_problems(body):
    found = [
        f"Unchecked step handed to the user: '{step.strip()}'. Run it yourself and report the result. "
        f"If no tool you have can run it, start the line with {FULL_LABEL} and say what you tried."
        for step in UNCHECKED.findall(body)
        if FULL_LABEL not in step
    ]
    if re.search(r"\[UNVERIFIED\]", body):
        found.append(f"Write the label in full as {FULL_LABEL}.")
    danger = MERGE_DANGER.search(body)
    if not danger:
        found.append("Reviewer notes need a 'Merge danger:' bullet.")
    elif not BREAKING_VERDICT.search(danger.group(1)):
        found.append(
            "'Merge danger:' must say BREAKING (and what breaks) or 'Not breaking' (and why)."
        )
    if "Not verified:" not in body:
        found.append(
            "Reviewer notes need a 'Not verified:' bullet: each consumer, CI job or claim "
            "not exercised by a run you can link, or 'none' with the run that proves it."
        )
    return found + length_problems(body)


def opening_paragraphs(body):
    """The two paragraphs before Reviewer notes, without headings or the ticket line."""
    head = body.split(REVIEWER_NOTES, 1)[0]
    blocks = [block.strip() for block in re.split(r"\n\s*\n", head)]
    prose = [
        b for b in blocks if b and not b.startswith("#") and not TICKET_LINE.match(b)
    ]
    return prose[:2]


def reviewer_bullets(body):
    if REVIEWER_NOTES not in body:
        return 0
    notes = body.split(REVIEWER_NOTES, 1)[1].split("\n#", 1)[0]
    return len(TOP_BULLET.findall(notes))


def length_problems(body):
    found = [
        f"Paragraph {number} has {count} sentences; keep it to at most {MAX_SENTENCES} sentences."
        for number, paragraph in enumerate(opening_paragraphs(body), 1)
        if (count := len(SENTENCE_END.findall(paragraph))) > MAX_SENTENCES
    ]
    bullets = reviewer_bullets(body)
    if bullets > MAX_BULLETS:
        found.append(
            f"Reviewer notes have {bullets} bullets; keep them to at most {MAX_BULLETS} bullets."
        )
    return found


def main():
    hook = json.load(sys.stdin)
    if hook.get("tool_name") != "Bash":
        return 0
    body = pr_body(hook.get("tool_input", {}).get("command", ""))
    found = body_problems(INLINE_CODE.sub("", body)) if body is not None else []
    if found:
        print("\n".join(found), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
