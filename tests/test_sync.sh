#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SYNC="$ROOT/at/hooks/sync/sync.sh"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
export GIT_CONFIG_GLOBAL=/dev/null GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t

fail() { echo "FAIL: $*" >&2; exit 1; }
assert_eq() { [ "$1" = "$2" ] || fail "$3: expected '$2', got '$1'"; }
assert_contains() { case "$1" in *"$2"*) ;; *) fail "output lacks '$2': $1" ;; esac; }
assert_lacks() { case "$1" in *"$2"*) fail "output has '$2': $1" ;; esac; }

new_test_dir() { mktemp -d "$WORK/test.XXXXXX"; }

# In a new TEST_DIR: a bare remote on branch $1 (default main), a clone to work in, and a second clone that pushes.
seed() {
  local branch="${1:-main}"
  TEST_DIR="$(new_test_dir)"
  git init -q --bare -b "$branch" "$TEST_DIR/remote.git"
  git clone -q "$TEST_DIR/remote.git" "$TEST_DIR/other" 2> /dev/null
  git -C "$TEST_DIR/other" commit -q --allow-empty -m first
  git -C "$TEST_DIR/other" push -q origin "$branch"
  git clone -q "$TEST_DIR/remote.git" "$TEST_DIR/work"
}

push_main() {
  local age_seconds="$1" date
  date="$(($(date +%s) - age_seconds)) +0000"
  GIT_COMMITTER_DATE="$date" git -C "$TEST_DIR/other" commit -q --allow-empty -m "main $age_seconds"
  git -C "$TEST_DIR/other" push -q origin main
}

feature_branch() {
  git -C "$TEST_DIR/work" switch -q -c feat/x
  git -C "$TEST_DIR/work" commit -q --allow-empty -m feature
  git -C "$TEST_DIR/work" push -q -u origin feat/x 2> /dev/null
}

run_sync() { (cd "$1" && bash "$SYNC"); }

test_main_is_pulled() {
  seed
  push_main 60
  local out
  out="$(run_sync "$TEST_DIR/work")"
  assert_contains "$out" "pulled 1 commit(s) from origin/main"
  assert_eq "$(git -C "$TEST_DIR/work" rev-parse HEAD)" "$(git -C "$TEST_DIR/other" rev-parse HEAD)" "main HEAD"
}

test_feature_branch_is_pulled() {
  seed
  feature_branch
  git clone -q -b feat/x "$TEST_DIR/remote.git" "$TEST_DIR/pusher"
  git -C "$TEST_DIR/pusher" commit -q --allow-empty -m "teammate"
  git -C "$TEST_DIR/pusher" push -q origin feat/x
  local out
  out="$(run_sync "$TEST_DIR/work")"
  assert_contains "$out" "pulled 1 commit(s) from origin/feat/x"
}

test_stale_main_asks_for_merge() {
  seed
  feature_branch
  push_main $((4 * 3600))
  local out
  out="$(run_sync "$TEST_DIR/work")"
  assert_contains "$out" "Merge origin/main into feat/x"
}

test_fresh_main_does_not_ask_for_merge() {
  seed
  feature_branch
  push_main 3600
  local out
  out="$(run_sync "$TEST_DIR/work")"
  assert_lacks "$out" "Merge"
}

test_diverged_branch_is_reported() {
  seed
  push_main 60
  git -C "$TEST_DIR/work" commit -q --allow-empty -m local
  local out
  out="$(run_sync "$TEST_DIR/work")"
  assert_contains "$out" "cannot fast-forward"
}

test_outside_a_repo_is_silent() {
  local dir
  dir="$(new_test_dir)"
  assert_eq "$(run_sync "$dir")" "" "output outside a repo"
}

test_branch_is_pulled_without_a_default_branch() {
  seed develop
  git -C "$TEST_DIR/work" remote set-head origin -d
  git -C "$TEST_DIR/other" commit -q --allow-empty -m second
  git -C "$TEST_DIR/other" push -q origin develop
  local out
  out="$(run_sync "$TEST_DIR/work")"
  assert_contains "$out" "pulled 1 commit(s) from origin/develop"
}

test_main_is_pulled; echo "ok main is pulled"
test_branch_is_pulled_without_a_default_branch; echo "ok pulled without a default branch"
test_feature_branch_is_pulled; echo "ok feature branch is pulled"
test_stale_main_asks_for_merge; echo "ok stale main asks for merge"
test_fresh_main_does_not_ask_for_merge; echo "ok fresh main does not ask for merge"
test_diverged_branch_is_reported; echo "ok diverged branch is reported"
test_outside_a_repo_is_silent; echo "ok outside a repo is silent"
echo "All sync tests passed."
