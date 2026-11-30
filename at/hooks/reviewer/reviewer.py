#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
"""Stop hook: a second Claude reviews the files this session edited for code the change does not need."""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "shared"))
from git import git
from transcript import blocks_of, watch_turn

DEFAULT_BRANCH = Path(__file__).resolve().parents[2] / "scripts/default-branch.sh"
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
VERDICT = {
    "type": "object",
    "properties": {"ok": {"type": "boolean"}, "reason": {"type": "string"}},
    "required": ["ok", "reason"],
    "additionalProperties": False,
}
PROMPT = """You review a code change for needless complexity. You did not write it. The diff is on stdin. It holds only the files this session edited.
For each change ask one question: can the same behavior ship with less code? Look for a new function or type with one caller, a wrapper that only forwards, an option nobody passes, a helper that the diff shows already exists, and handling for input that cannot occur.
Set ok to true if you find nothing, with an empty reason. Otherwise set ok to false. The reason has at most 5 lines, each one path:line - what to delete or reuse - why."""


def edited_files(transcript_path, root):
    """Repo-relative paths that an edit tool in this session wrote, in order."""
    found = []
    for block in blocks_of(transcript_path):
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


def base_revision(root):
    """The merge-base with the remote default branch, or HEAD when the repo has no remote."""
    picked = subprocess.run(
        ["bash", str(DEFAULT_BRANCH)],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if picked.returncode != 0:
        return "HEAD"
    return (git(root, "merge-base", picked.stdout.split()[1], "HEAD") or "HEAD").strip()


def diff_of(files, root):
    tracked = [
        name
        for name in files
        if git(root, "ls-files", "--error-unmatch", name) is not None
    ]
    text = (
        (git(root, "diff", base_revision(root), "--", *tracked) or "")
        if tracked
        else ""
    )
    for name in files:
        if name not in tracked:
            text += f"\nnew file {name}\n{(root / name).read_text(errors='replace')}"
    return text


def review(diff):
    """The reviewer's verdict, or a reason the review could not run."""
    command = [
        "claude",
        "-p",
        PROMPT,
        "--output-format",
        "json",
        "--json-schema",
        json.dumps(VERDICT),
        "--tools",
        "",
        "--settings",
        json.dumps({"disableAllHooks": True}),
        "--no-session-persistence",
    ]
    try:
        done = subprocess.run(
            command,
            input=diff,
            capture_output=True,
            text=True,
            check=False,
            timeout=280,
        )
        answer = json.loads(done.stdout)
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as error:
        return None, str(error) or type(error).__name__
    verdict = answer.get("structured_output") if isinstance(answer, dict) else None
    if not verdict:
        return None, str(answer.get("result") or done.stderr.strip() or "no verdict")[
            :200
        ]
    return verdict, None


def main():
    hook = json.load(sys.stdin)
    # The second stop in a row goes through: Claude has been told, and a block cannot loop.
    top = git(Path.cwd(), "rev-parse", "--show-toplevel")
    if hook.get("stop_hook_active") or top is None:
        return
    if watch_turn(hook.get("transcript_path") or ""):
        return
    root = Path(top.strip()).resolve()
    files = edited_files(hook["transcript_path"], root)
    diff = diff_of(files, root) if files else ""
    if not diff.strip():
        return
    verdict, problem = review(diff)
    if verdict is None:
        print(json.dumps({"systemMessage": f"reviewer not measured: {problem}"}))
    elif not verdict["ok"]:
        print(json.dumps({"decision": "block", "reason": verdict["reason"]}))


if __name__ == "__main__":
    main()
