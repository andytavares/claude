#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Print each reason a Claude Code /steward watch cannot run here. Exit 1 if there is one."""

import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

# Minimums from https://code.claude.com/docs/en/ship-command#prerequisites-for-%2Fship-and-%2Fsteward
MINIMUMS = {
    "claude": ("2.1.330", "run `claude update`"),
    "gh": ("2.63", "update the GitHub CLI: https://cli.github.com"),
    "git": ("2.38", "update git"),
}
VERSION = re.compile(r"\d+(?:\.\d+)+")
GIT_ANY = re.compile(r"^Bash\(git[ :]\*\)$")
GIT_PUSH_OR_COMMIT = re.compile(r"^Bash\(git (?:push|commit)\b")
OFF_SKILLS = ("ship-local", "steward")


def as_tuple(version):
    return tuple(int(part) for part in version.split("."))


def tool_problem(tool):
    minimum, fix = MINIMUMS[tool]
    if shutil.which(tool) is None:
        return f"{tool} is not installed: {fix}"
    done = subprocess.run(
        [tool, "--version"], capture_output=True, text=True, check=False
    )
    found = VERSION.search(done.stdout)
    if found is None:
        return f"{tool} printed no version: {fix}"
    if as_tuple(found.group(0)) < as_tuple(minimum):
        return f"{tool} {found.group(0)} is older than {minimum}: {fix}"
    return None


def gh_auth_problem():
    if shutil.which("gh") is None:
        return None
    done = subprocess.run(
        ["gh", "auth", "status", "--hostname", "github.com"],
        capture_output=True,
        check=False,
    )
    return None if done.returncode == 0 else "gh is not signed in: run `gh auth login`"


def environment_problems():
    found = []
    # SHIP_PREFLIGHT_SYSTEM lets the tests stand in for another operating system.
    if os.environ.get("SHIP_PREFLIGHT_SYSTEM", platform.system()) == "Windows":
        found.append("native Windows cannot run a watch: use WSL")
    if os.environ.get("CLAUDE_CODE_DISABLE_SHIP"):
        found.append("CLAUDE_CODE_DISABLE_SHIP is set in the shell: unset it")
    return found


def settings_files():
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    user = config / "settings.json"
    # Set but empty (install.sh): no repo yet, so read only the user settings.
    repo = os.environ.get("SHIP_PREFLIGHT_REPO", str(Path.cwd()))
    if not repo:
        return [user]
    project = Path(repo) / ".claude"
    return [
        user,
        project / "settings.json",
        project / "settings.local.json",
    ]


def rule_problems(permissions):
    found = [
        f"deny rule {rule}"
        for rule in permissions.get("deny", [])
        if GIT_ANY.match(rule) or GIT_PUSH_OR_COMMIT.match(rule)
    ]
    found += [
        f"ask rule {rule}" for rule in permissions.get("ask", []) if GIT_ANY.match(rule)
    ]
    if permissions.get("defaultMode") == "bypassPermissions":
        found.append("defaultMode bypassPermissions")
    return found


def setting_problems(settings):
    found = rule_problems(settings.get("permissions") or {})
    if (settings.get("env") or {}).get("CLAUDE_CODE_DISABLE_SHIP"):
        found.append("env CLAUDE_CODE_DISABLE_SHIP")
    if settings.get("disableBundledSkills"):
        found.append("disableBundledSkills")
    overrides = settings.get("skillOverrides") or {}
    found += [
        f"skillOverrides {name}" for name in OFF_SKILLS if overrides.get(name) == "off"
    ]
    return found


def file_problems(path):
    if not path.is_file():
        return []
    try:
        settings = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [f"could not read {path} as JSON: fix it, then run this again"]
    return [
        f"{path}: {item} blocks a watch: remove it"
        for item in setting_problems(settings)
    ]


def watch_blockers():
    found = [tool_problem(tool) for tool in MINIMUMS] + [gh_auth_problem()]
    found += environment_problems()
    for path in settings_files():
        found += file_problems(path)
    return [line for line in found if line]


if __name__ == "__main__":
    blockers = watch_blockers()
    print("\n".join(blockers), end="\n" if blockers else "")
    sys.exit(1 if blockers else 0)
