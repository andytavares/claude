import json
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import sealed_env

SCRIPT = Path(__file__).parent.parent / "at/scripts/ship_preflight.py"
READY = {
    "claude": "2.1.332 (Claude Code)",
    "gh": "gh version 2.102.1 (2026-10-20)",
    "git": "git version 2.54.0",
}


def fake_tools(tmp_path, versions=READY, signed_in=True):
    """Fake claude, gh and git on PATH that print the given versions."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    for tool, line in versions.items():
        # Signed in to github.com only: a bare `gh auth status` fails on another host.
        auth = (
            f'[ "$*" = "auth status --hostname github.com" ] && exit {0 if signed_in else 1}\n'
            '[ "$1" = auth ] && exit 1\n'
            if tool == "gh"
            else ""
        )
        (bin_dir / tool).write_text(f"#!/bin/sh\n{auth}echo '{line}'\n")
        (bin_dir / tool).chmod(0o755)
    return bin_dir


def run(tmp_path, settings=None, **env):
    config = tmp_path / "config"
    config.mkdir(exist_ok=True)
    if settings is not None:
        (config / "settings.json").write_text(json.dumps(settings))
    environment = {
        **sealed_env(tmp_path),
        "PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin",
        "CLAUDE_CONFIG_DIR": str(config),
        "SHIP_PREFLIGHT_SYSTEM": "Darwin",
        **env,
    }
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        env=environment,
    )


def test_prints_nothing_and_exits_0_when_every_need_passes(tmp_path):
    fake_tools(tmp_path)
    done = run(tmp_path, {"permissions": {"defaultMode": "auto"}})
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


OLD_VERSIONS = {
    "claude": ("2.1.329 (Claude Code)", "claude 2.1.329 is older than 2.1.330"),
    "gh": ("gh version 2.62.9 (2024-11-01)", "gh 2.62.9 is older than 2.63"),
    "git": ("git version 2.37.1", "git 2.37.1 is older than 2.38"),
}


@pytest.mark.parametrize("tool", OLD_VERSIONS)
def test_names_a_tool_older_than_ship_needs(tmp_path, tool):
    line, message = OLD_VERSIONS[tool]
    fake_tools(tmp_path, {**READY, tool: line})
    done = run(tmp_path)
    assert done.returncode == 1
    assert message in done.stdout


def test_names_a_missing_tool(tmp_path):
    versions = {key: value for key, value in READY.items() if key != "gh"}
    fake_tools(tmp_path, versions)
    done = run(tmp_path)
    assert done.returncode == 1
    assert "gh is not installed" in done.stdout


def test_names_gh_when_it_is_not_signed_in(tmp_path):
    fake_tools(tmp_path, signed_in=False)
    done = run(tmp_path)
    assert done.returncode == 1
    assert "gh auth login" in done.stdout


def test_native_windows_cannot_watch(tmp_path):
    fake_tools(tmp_path)
    done = run(tmp_path, SHIP_PREFLIGHT_SYSTEM="Windows")
    assert done.returncode == 1
    assert "Windows" in done.stdout


def test_names_the_variable_that_turns_ship_off(tmp_path):
    fake_tools(tmp_path)
    done = run(tmp_path, CLAUDE_CODE_DISABLE_SHIP="1")
    assert done.returncode == 1
    assert "CLAUDE_CODE_DISABLE_SHIP" in done.stdout


@pytest.mark.parametrize(
    "settings, word",
    [
        ({"env": {"CLAUDE_CODE_DISABLE_SHIP": "1"}}, "CLAUDE_CODE_DISABLE_SHIP"),
        ({"disableBundledSkills": True}, "disableBundledSkills"),
        ({"skillOverrides": {"ship-local": "off"}}, "ship-local"),
        ({"skillOverrides": {"steward": "off"}}, "steward"),
        ({"permissions": {"deny": ["Bash(git push *)"]}}, "Bash(git push *)"),
        ({"permissions": {"deny": ["Bash(git commit:*)"]}}, "Bash(git commit:*)"),
        ({"permissions": {"ask": ["Bash(git *)"]}}, "Bash(git *)"),
        ({"permissions": {"defaultMode": "bypassPermissions"}}, "bypassPermissions"),
    ],
)
def test_names_a_user_setting_that_blocks_ship(tmp_path, settings, word):
    fake_tools(tmp_path)
    done = run(tmp_path, settings)
    assert done.returncode == 1
    assert word in done.stdout
    assert str(tmp_path / "config/settings.json") in done.stdout


def test_a_deny_rule_on_another_command_does_not_block(tmp_path):
    settings = {"permissions": {"deny": ["Bash(rm -rf *)", "Bash(git rebase *)"]}}
    fake_tools(tmp_path)
    done = run(tmp_path, settings)
    assert (done.returncode, done.stdout) == (0, "")


def test_reads_the_project_settings_too(tmp_path):
    project = tmp_path / ".claude"
    project.mkdir()
    (project / "settings.local.json").write_text(
        json.dumps({"skillOverrides": {"ship-local": "off"}})
    )
    fake_tools(tmp_path)
    done = run(tmp_path)
    assert done.returncode == 1
    assert "settings.local.json" in done.stdout


def test_a_settings_file_that_is_not_json_is_named_not_fatal(tmp_path):
    config = tmp_path / "config"
    config.mkdir()
    (config / "settings.json").write_text("{not json")
    fake_tools(tmp_path)
    done = run(tmp_path)
    assert done.returncode == 1
    assert "could not read" in done.stdout
    assert done.stderr == ""


def test_reads_the_project_settings_of_the_given_repo(tmp_path):
    fake_tools(tmp_path)
    repo = tmp_path / "repo"
    (repo / ".claude").mkdir(parents=True)
    (repo / ".claude/settings.json").write_text(
        json.dumps({"disableBundledSkills": True})
    )
    done = run(tmp_path, SHIP_PREFLIGHT_REPO=str(repo))
    assert done.returncode == 1
    assert str(repo / ".claude/settings.json") in done.stdout


def test_an_empty_repo_reads_only_the_user_settings(tmp_path):
    fake_tools(tmp_path)
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude/settings.json").write_text(
        json.dumps({"disableBundledSkills": True})
    )
    done = run(tmp_path, SHIP_PREFLIGHT_REPO="")
    assert (done.returncode, done.stdout) == (0, "")
