#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
H="$WORK/home"
C="$H/.claude"
ORIGINAL_CLAUDE_MD=$'# Rules\n\n## Code\n\n- keep it small\n'

fail() { echo "FAIL: $*" >&2; exit 1; }
assert_exists() { [ -e "$1" ] || fail "missing $1"; }
assert_gone() { [ ! -e "$1" ] || fail "should not exist: $1"; }
assert_eq() { [ "$1" = "$2" ] || fail "$3: expected '$2', got '$1'"; }
assert_contains() { grep -qF -- "$2" "$1" || fail "$1 lacks '$2'"; }

seed_home() {
  rm -rf "$H"
  mkdir -p "$C/rules" "$C/skills/mine" "$C/skills/research" "$C/skills/google-review" "$C/skills/design-doc" "$C/skills/investigate-build" "$C/agents" "$C/hooks/clean-gate"
  echo "my own skill" > "$C/skills/mine/SKILL.md"
  echo "loose copy from an earlier install" > "$C/skills/research/SKILL.md"
  echo "loose copy from an earlier install" > "$C/agents/worker.md"
  echo "retired skill from an earlier install" > "$C/skills/google-review/SKILL.md"
  echo "retired skill from an earlier install" > "$C/skills/design-doc/SKILL.md"
  echo "loose skill the diagnose skill replaces" > "$C/skills/investigate-build/SKILL.md"
  echo "retired agent from an earlier install" > "$C/agents/google-code-reviewer.md"
  echo "loose copy from an earlier install" > "$C/hooks/clean-gate/gate.py"
  echo "global rule this repo now keeps to itself" > "$C/rules/plugin-evals.md"
  mkdir -p "$C/harness/hooks"
  echo "standalone harness from the first tutorial" > "$C/harness/hooks/rules_gate.py"
  printf '%s' "$ORIGINAL_CLAUDE_MD" > "$C/CLAUDE.md"
  cat > "$C/settings.json" << 'JSON'
{"theme":"dark","hooks":{
  "PreToolUse":[{"matcher":"Bash","hooks":[{"type":"command","command":"git-ai checkpoint"}]}],
  "PostToolUse":[{"hooks":[{"type":"command","command":"python3 ~/tools/clean-gate/gate.py"}]}],
  "Stop":[{"hooks":[{"type":"command","command":"uv run --script \"$HOME/.claude/hooks/clean-gate/gate.py\" check --hook stop"}]},
          {"hooks":[{"type":"command","command":"bash ~/.claude/harness/hooks/dup_gate.sh"}]}]}}
JSON
}

# One runtime folder for every install, so uv, Python and Node download once.
export AT_RUNTIME_DIR="${AT_TEST_PLUGIN_DATA:-$HOME/.cache/at-test-plugin-data}"
run_install() { HOME="$H" bash "$ROOT/install.sh" "$@"; }
run_uninstall() { HOME="$H" bash "$ROOT/uninstall.sh" "$@"; }

assert_settings_kept_without_old_gate() {
  python3 -c '
import json, sys
d = json.load(open(sys.argv[1]))
assert d["theme"] == "dark"
assert d["hooks"]["PreToolUse"][0]["hooks"][0]["command"] == "git-ai checkpoint"
assert d["hooks"]["PostToolUse"][0]["hooks"][0]["command"] == "python3 ~/tools/clean-gate/gate.py", "user hook removed"
assert "Stop" not in d["hooks"], "old clean-gate Stop hook still in settings.json"' "$C/settings.json" \
    || fail "settings.json not as expected"
}

assert_plugin_installed() {
  cmp -s "$ROOT/global/CLAUDE.md" "$C/rules/operating.md" || fail "operating rules not installed"
  assert_eq "$(cat "$C/CLAUDE.md")" "$(printf '%s' "$ORIGINAL_CLAUDE_MD")" "user CLAUDE.md untouched"
  assert_exists "$C/rules/clean-code.md"
  assert_exists "$C/rules/writing.md"
  assert_exists "$C/rules/environment.md"
  assert_exists "$C/skills/at/.claude-plugin/plugin.json"
  assert_exists "$C/skills/at/hooks/hooks.json"
  assert_exists "$C/skills/at/skills/word-salad/SKILL.md"
  assert_exists "$C/skills/at/skills/cone-of-shame/SKILL.md"
  assert_exists "$C/skills/at/skills/tests/SKILL.md"
  ! grep -rlE '^model: *sonnet' "$C/skills/at" || fail "a skill or agent still sets model: sonnet"
  assert_eq "$(cat "$C/skills/at/.source-repo")" "$ROOT" "recorded source repo"
  [ -x "$C/skills/at/hooks/clean-gate/gate.py" ] || fail "gate.py not executable"
  assert_exists "$C/skills/at/hooks/clean-gate/gate.py.lock"
  [ -x "$C/skills/at/hooks/harness/harness.py" ] || fail "harness.py not executable"
  assert_exists "$C/skills/at/hooks/shared/hunks.py"
  assert_exists "$C/skills/at/hooks/harness/vale.ini"
  assert_exists "$C/skills/at/skills/harness-setup/SKILL.md"
  # shellcheck disable=SC2016 # the literal ${CLAUDE_PLUGIN_ROOT} is what hooks.json holds
  assert_contains "$C/skills/at/hooks/hooks.json" 'bash \"${CLAUDE_PLUGIN_ROOT}/scripts/run.sh\" \"${CLAUDE_PLUGIN_ROOT}/hooks/harness/harness.py\" can-fail'
  [ -x "$AT_RUNTIME_DIR/uv/0.11.2/uv" ] || fail "install did not download the plugin uv"
}

assert_loose_copies_removed() {
  assert_gone "$C/skills/research"
  assert_gone "$C/agents/worker.md"
  assert_gone "$C/skills/google-review"
  assert_gone "$C/skills/design-doc"
  assert_gone "$C/skills/investigate-build"
  assert_gone "$C/agents/google-code-reviewer.md"
  assert_gone "$C/hooks/clean-gate"
  assert_gone "$C/rules/plugin-evals.md"
  assert_gone "$C/harness"
}

test_install() {
  seed_home
  run_install > "$WORK/out.txt"
  assert_plugin_installed
  assert_loose_copies_removed
  assert_settings_kept_without_old_gate
  assert_eq "$(cat "$C/skills/mine/SKILL.md")" "my own skill" "unrelated skill"
  assert_contains "$WORK/out.txt" 'Installed.'
  assert_contains "$WORK/out.txt" '/reload-plugins'
}

# A PATH whose gh is too old, so the ship preflight fails; install must still pass.
test_install_reports_ship_mode_off_and_still_succeeds() {
  seed_home
  local bin="$WORK/old-gh" status=0
  mkdir -p "$bin"
  printf '#!/bin/sh\necho "gh version 2.40.0 (2023-12-01)"\n' > "$bin/gh"
  chmod +x "$bin/gh"
  HOME="$H" PATH="$bin:$PATH" bash "$ROOT/install.sh" > "$WORK/out.txt" 2>&1 || status=$?
  assert_eq "$status" 0 "install exit status when ship mode is off"
  assert_contains "$WORK/out.txt" "ship mode: off"
  assert_contains "$WORK/out.txt" "gh 2.40.0 is older than 2.63"
  assert_contains "$WORK/out.txt" "docs/ship-setup.md"
  assert_plugin_installed
}

# Fakes every tool the preflight reads, and a clean config dir, so the result is the same on any machine.
test_install_reports_ship_mode_ready() {
  seed_home
  local bin="$WORK/ready" tool
  mkdir -p "$bin"
  printf '#!/bin/sh\necho "2.1.332 (Claude Code)"\n' > "$bin/claude"
  # shellcheck disable=SC2016 # $1 is for the fake gh script, not this shell
  printf '#!/bin/sh\n[ "$1" = auth ] && exit 0\necho "gh version 2.102.1 (2026-10-20)"\n' > "$bin/gh"
  printf '#!/bin/sh\necho "git version 2.54.0"\n' > "$bin/git"
  for tool in claude gh git; do chmod +x "$bin/$tool"; done
  (cd "$WORK" && HOME="$H" PATH="$bin:$PATH" CLAUDE_CODE_DISABLE_SHIP='' \
    bash "$ROOT/install.sh" > "$WORK/out.txt" 2>&1)
  assert_contains "$WORK/out.txt" "ship mode: ready"
}

test_install_into_claude_md() {
  seed_home
  run_install --rules-in claude-md > /dev/null
  cmp -s "$ROOT/global/CLAUDE.md" "$C/CLAUDE.md" || fail "CLAUDE.md not installed"
  assert_gone "$C/rules/operating.md"
  run_install --rules-in claude-md > /dev/null
  for backup in "$C"/CLAUDE.md.bak-install-*; do assert_contains "$backup" '## Code'; done
  run_install > /dev/null
  assert_eq "$(cat "$C/CLAUDE.md")" "$(printf '%s' "$ORIGINAL_CLAUDE_MD")" "CLAUDE.md restored when rules move back"
  assert_exists "$C/rules/operating.md"
  echo "my edit after the restore" >> "$C/CLAUDE.md"
  run_uninstall > /dev/null
  assert_contains "$C/CLAUDE.md" "my edit after the restore"
}

test_upgrade_from_an_install_without_the_marker() {
  seed_home
  run_install --rules-in claude-md > /dev/null
  rm "$C/.at-claude-md"
  run_install > /dev/null
  assert_eq "$(cat "$C/CLAUDE.md")" "$(printf '%s' "$ORIGINAL_CLAUDE_MD")" "old install migrated"
}

test_restore_after_the_rules_changed() {
  seed_home
  run_install --rules-in claude-md > /dev/null
  echo "rules from an older version of this repo" > "$C/CLAUDE.md"
  run_uninstall > "$WORK/out.txt"
  assert_eq "$(cat "$C/CLAUDE.md")" "$(printf '%s' "$ORIGINAL_CLAUDE_MD")" "uninstall restores an older install"
  seed_home
  run_install --rules-in claude-md > /dev/null
  echo "rules from an older version of this repo" > "$C/CLAUDE.md"
  run_install > /dev/null
  assert_eq "$(cat "$C/CLAUDE.md")" "$(printf '%s' "$ORIGINAL_CLAUDE_MD")" "default install restores an older install"
}

test_install_honours_config_dir() {
  seed_home
  local other="$WORK/config"
  rm -rf "$other"
  HOME="$H" CLAUDE_CONFIG_DIR="$other" bash "$ROOT/install.sh" > /dev/null
  assert_exists "$other/rules/operating.md"
  assert_exists "$other/skills/at/.claude-plugin/plugin.json"
  assert_gone "$C/rules/operating.md"
  HOME="$H" CLAUDE_CONFIG_DIR="$other" bash "$ROOT/uninstall.sh" > /dev/null
  assert_gone "$other/skills/at"
}

test_uninstall() {
  seed_home
  run_install --rules-in claude-md > /dev/null
  run_uninstall > "$WORK/out.txt"
  assert_gone "$C/skills/at"
  assert_gone "$C/rules/clean-code.md"
  assert_gone "$C/rules/writing.md"
  assert_gone "$C/rules/operating.md"
  assert_eq "$(cat "$C/CLAUDE.md")" "$(printf '%s' "$ORIGINAL_CLAUDE_MD")" "CLAUDE.md restored"
  assert_eq "$(cat "$C/skills/mine/SKILL.md")" "my own skill" "unrelated skill"
}

test_install_with_broken_uv_and_python_on_path() {
  seed_home
  local bin="$WORK/bin"
  mkdir -p "$bin"
  for tool in uv uvx python3 python; do
    printf '#!/bin/sh\necho broken >&2\nexit 1\n' > "$bin/$tool"
    chmod +x "$bin/$tool"
  done
  HOME="$H" PATH="$bin:/bin:/usr/bin" /bin/bash "$ROOT/install.sh" > "$WORK/out.txt" 2>&1 \
    || fail "install failed with broken uv and python3 on PATH: $(cat "$WORK/out.txt")"
  ! grep -q broken "$WORK/out.txt" || fail "install used a uv or python3 from PATH"
  assert_settings_kept_without_old_gate
}

test_uninstall_removes_the_runtime() {
  seed_home
  run_install > /dev/null
  mkdir -p "$C/at-runtime/cache"
  run_uninstall > /dev/null
  assert_gone "$C/at-runtime"
  assert_exists "$AT_RUNTIME_DIR/uv/0.11.2/uv"
}

test_install_fails_when_the_runtime_cannot_download() {
  seed_home
  local bin="$WORK/no-net" status=0
  mkdir -p "$bin"
  printf '#!/bin/sh\nexit 1\n' > "$bin/curl"
  chmod +x "$bin/curl"
  HOME="$H" AT_RUNTIME_DIR="$WORK/empty-runtime" PATH="$bin:/bin:/usr/bin" \
    bash "$ROOT/install.sh" > "$WORK/out.txt" 2>&1 || status=$?
  assert_eq "$status" 1 "exit status when the runtime cannot download"
  assert_contains "$WORK/out.txt" "could not download"
  assert_gone "$C/skills/at"
}

seed_radar_install() {
  mkdir -p "$C/skills/at/radar" "$C/skills/at/bin" "$C/skills/at/workflows" "$C/skills/at/skills/radar"
  echo '{"vault": "/tmp/vault"}' > "$C/at-radar.json"
}

assert_radar_and_fleet_gone() {
  assert_gone "$C/skills/at/radar"
  assert_gone "$C/skills/at/bin"
  assert_gone "$C/skills/at/workflows"
  for skill in radar intake dispatch fleet; do assert_gone "$C/skills/at/skills/$skill"; done
  assert_gone "$C/at-radar.json"
  python3 -c '
import json, sys
h = json.load(open(sys.argv[1]))["hooks"]
assert sorted(h) == ["PostToolUse", "PreToolUse", "SessionStart", "Stop"], list(h)' "$C/skills/at/hooks/hooks.json" || fail "hooks other than the clean gate, zsh guard, sync and pr-checks installed"
}

test_install_removes_retired_radar() {
  seed_home
  seed_radar_install
  run_install > /dev/null
  assert_radar_and_fleet_gone
}

seed_renamed_skills_install() {
  mkdir -p "$C/skills/at/skills/retro" "$C/skills/at/skills/review"
  echo "renamed skill from an earlier install" > "$C/skills/at/skills/retro/SKILL.md"
  echo "renamed skill from an earlier install" > "$C/skills/at/skills/review/SKILL.md"
}

test_install_replaces_renamed_skills() {
  seed_home
  seed_renamed_skills_install
  run_install > /dev/null
  assert_gone "$C/skills/at/skills/retro"
  assert_gone "$C/skills/at/skills/review"
  assert_exists "$C/skills/at/skills/postmortem/SKILL.md"
  assert_exists "$C/skills/at/skills/code-review/SKILL.md"
}

test_install_rejects_the_retired_radar_flag() {
  seed_home
  local before status=0
  before="$(find "$C" | sort)"
  run_install --radar > "$WORK/out.txt" 2>&1 || status=$?
  assert_eq "$status" 1 "exit status for --radar"
  assert_contains "$WORK/out.txt" 'unknown option'
  assert_eq "$(find "$C" | sort)" "$before" "files changed for --radar"
}

test_uninstall_removes_retired_radar_config() {
  seed_home
  run_install > /dev/null
  echo '{"vault": "/tmp/vault"}' > "$C/at-radar.json"
  run_uninstall > /dev/null
  assert_gone "$C/at-radar.json"
}

test_uninstall_keeps_the_data_store() {
  seed_home
  run_install > /dev/null
  mkdir -p "$H/at-skills-data/github.com/example-org/app"
  echo "term" > "$H/at-skills-data/github.com/example-org/app/GLOSSARY.md"
  run_uninstall > /dev/null
  assert_exists "$H/at-skills-data/github.com/example-org/app/GLOSSARY.md"
}

test_uninstall_rejects_unknown_option() {
  seed_home
  run_install > /dev/null
  local status=0
  run_uninstall --bogus > "$WORK/out.txt" 2>&1 || status=$?
  assert_eq "$status" 1 "exit status for an unknown option"
  assert_exists "$C/skills/at"
}

test_install; echo "ok install"
test_install_reports_ship_mode_off_and_still_succeeds; echo "ok install reports ship mode off"
test_install_reports_ship_mode_ready; echo "ok install reports ship mode ready"
test_install_into_claude_md; echo "ok install into CLAUDE.md"
test_install_honours_config_dir; echo "ok install honours CLAUDE_CONFIG_DIR"
test_restore_after_the_rules_changed; echo "ok restore after the rules changed"
test_upgrade_from_an_install_without_the_marker; echo "ok upgrade from an install without the marker"
test_uninstall; echo "ok uninstall"
test_install_with_broken_uv_and_python_on_path; echo "ok install ignores uv and python3 on PATH"
test_uninstall_removes_the_runtime; echo "ok uninstall removes the runtime"
test_install_fails_when_the_runtime_cannot_download; echo "ok install fails without the runtime"
test_install_removes_retired_radar; echo "ok install removes retired radar"
test_install_replaces_renamed_skills; echo "ok install replaces renamed skills"
test_install_rejects_the_retired_radar_flag; echo "ok install rejects the retired radar flag"
test_uninstall_removes_retired_radar_config; echo "ok uninstall removes retired radar config"
test_uninstall_keeps_the_data_store; echo "ok uninstall keeps the data store"
test_uninstall_rejects_unknown_option; echo "ok uninstall rejects unknown option"
echo "All install tests passed."
