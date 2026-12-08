#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$ROOT/at/scripts/run.sh"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
# One plugin data folder for every run, filled once by tests/setup_runtime.sh, so no test downloads.
export AT_RUNTIME_DIR="${AT_TEST_PLUGIN_DATA:-$HOME/.cache/at-test-plugin-data}"
[ -x "$AT_RUNTIME_DIR/uv/0.11.2/uv" ] || { echo "FAIL: no plugin runtime in $AT_RUNTIME_DIR; run: bash tests/setup_runtime.sh" >&2; exit 1; }

fail() { echo "FAIL: $*" >&2; exit 1; }
assert_eq() { [ "$1" = "$2" ] || fail "$3: expected '$2', got '$1'"; }
assert_contains() { grep -qF -- "$2" <<< "$1" || fail "$3: '$2' not in '$1'"; }

new_test_dir() { mktemp -d "$WORK/test.XXXXXX"; }

# A repo and shell that ask for Python 3.10 everywhere, with broken tools first on PATH.
setup_hostile() {
  local dir="$1"
  mkdir -p "$dir/repo" "$dir/bin"
  echo 3.10 > "$dir/repo/.python-version"
  echo 'python-preference = "only-system"' > "$dir/repo/uv.toml"
  for tool in uv uvx python3 python node npx; do
    printf '#!/bin/sh\necho broken >&2\nexit 1\n' > "$dir/bin/$tool"
    chmod +x "$dir/bin/$tool"
  done
  printf '# /// script\n# requires-python = ">=3.12"\n# dependencies = []\n# ///\n%s\n' \
    'import os, subprocess, sys; print(sys.version_info[:2] >= (3, 12), sys.argv[1:]); print(subprocess.run([os.environ["AT_UV"], "tool", "run", "--from", os.environ["AT_NODE_PACKAGE"], "node", "--version"], capture_output=True, text=True).stdout.strip())' \
    > "$dir/probe.py"
}

hostile() {
  local dir="$1"
  shift
  (cd "$dir/repo" && env PATH="$dir/bin:/usr/bin:/bin" UV_PYTHON=3.10 VIRTUAL_ENV=/nowhere \
    PYTHONPATH=/nowhere UV_PYTHON_PREFERENCE=only-system bash "$SCRIPT" "$@")
}

test_runs_plugin_python_and_node() {
  local dir out
  dir="$(new_test_dir)"
  setup_hostile "$dir"
  out="$(hostile "$dir" "$dir/probe.py" --flag value 2>&1)"
  assert_eq "$(sed -n 1p <<< "$out")" "True ['--flag', 'value']" "python and args"
  assert_eq "$(sed -n 2p <<< "$out")" "v22.20.0" "node version"
}

test_writes_nothing_into_the_repo() {
  local dir
  dir="$(new_test_dir)"
  setup_hostile "$dir"
  hostile "$dir" "$dir/probe.py" > /dev/null 2>&1 || fail "probe did not run"
  assert_eq "$(cd "$dir/repo" && find . -mindepth 1 | sort | tr '\n' ' ')" "./.python-version ./uv.toml " "repo files"
}

test_no_args_is_a_usage_error() {
  local status=0
  bash "$SCRIPT" > /dev/null 2>&1 || status=$?
  assert_eq "$status" 64 "exit status with no script"
}

test_failed_download_fails() {
  local dir out status=0
  dir="$(new_test_dir)"
  mkdir -p "$dir/bin"
  printf '#!/bin/sh\nexit 1\n' > "$dir/bin/curl"
  chmod +x "$dir/bin/curl"
  echo 'print("ran")' > "$dir/script.py"
  out="$(AT_RUNTIME_DIR="$dir/empty-data" PATH="$dir/bin:/usr/bin:/bin" bash "$SCRIPT" "$dir/script.py" 2>&1)" || status=$?
  assert_eq "$status" 1 "exit status when uv cannot download"
  assert_contains "$out" "could not download uv" "message when uv cannot download"
}

# run.sh calls sleep once per loop while it waits on a lock, so the stub's marker proves it never waited.
test_stale_lock_is_taken_over() {
  local dir data out
  dir="$(new_test_dir)"
  data="$dir/data"
  mkdir -p "$data/uv.lock.d" "$dir/bin"
  # Above every system's pid_max (Linux allows up to 4194304), so no process owns the lock.
  echo 2147483646 > "$data/uv.lock.d/pid"
  printf '#!/bin/sh\necho "uv ran"\n' > "$dir/fake-uv"
  chmod +x "$dir/fake-uv"
  # shellcheck disable=SC2016 # the fake installer expands $UV_UNMANAGED_INSTALL when run.sh pipes it to sh
  printf '#!/bin/sh\nmkdir -p "$UV_UNMANAGED_INSTALL" && cp %s "$UV_UNMANAGED_INSTALL/uv"\n' "$dir/fake-uv" > "$dir/fake-installer"
  printf '#!/bin/sh\ncat %s\n' "$dir/fake-installer" > "$dir/bin/curl"
  printf '#!/bin/sh\necho slept >> %s\n' "$dir/slept" > "$dir/bin/sleep"
  chmod +x "$dir/bin/curl" "$dir/bin/sleep"
  echo 'print("ran")' > "$dir/script.py"
  out="$(AT_RUNTIME_DIR="$data" PATH="$dir/bin:/usr/bin:/bin" bash "$SCRIPT" "$dir/script.py" 2>&1)" \
    || fail "stale lock blocked the run: $out"
  assert_eq "$out" "uv ran" "output after taking over the stale lock"
  [ ! -e "$dir/slept" ] || fail "run.sh waited on a stale lock"
}

test_repo_command_gets_the_caller_environment() {
  local dir out
  dir="$(new_test_dir)"
  setup_hostile "$dir"
  printf '# /// script\n# dependencies = []\n# ///\n%s\n' \
    "import subprocess, sys; from pathlib import Path; sys.path.insert(0, '$ROOT/at/hooks/harness'); import harness; print(subprocess.run(harness.as_caller('echo \"\$UV_PYTHON|\$UV_NO_CONFIG|\$AT_PROBE\"'), shell=True, capture_output=True, text=True).stdout.strip())" \
    > "$dir/caller.py"
  out="$(cd "$dir/repo" && UV_PYTHON=3.10 AT_PROBE=kept bash "$SCRIPT" "$dir/caller.py" 2>&1)"
  assert_eq "$out" "3.10||kept" "environment of the repo's command"
}

# Some bash builds, such as the one Nix installs, have no compgen builtin.
test_clears_caller_settings_without_compgen() {
  local dir out
  dir="$(new_test_dir)"
  printf '# /// script\n# dependencies = []\n# ///\n%s\n' \
    'import os; print(os.environ.get("UV_PYTHON"), os.environ.get("PIP_INDEX_URL"))' > "$dir/settings.py"
  # shellcheck disable=SC2016 # $0 and $@ expand in the inner bash
  out="$(UV_PYTHON=3.10 PIP_INDEX_URL=https://nowhere.invalid bash -c 'enable -n compgen 2> /dev/null; . "$0" "$@"' "$SCRIPT" "$dir/settings.py" 2>&1)"
  assert_eq "$out" "None None" "caller settings in a bash without compgen"
}

test_clears_caller_settings_without_compgen; echo "ok no compgen"
test_runs_plugin_python_and_node; echo "ok plugin python and node"
test_writes_nothing_into_the_repo; echo "ok repo untouched"
test_no_args_is_a_usage_error; echo "ok usage error"
test_failed_download_fails; echo "ok failed download"
test_repo_command_gets_the_caller_environment; echo "ok caller environment"
test_stale_lock_is_taken_over; echo "ok stale lock"
