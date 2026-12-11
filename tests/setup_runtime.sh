#!/usr/bin/env bash
# Download the plugin runtime, and the tools the tests start, once, so no test reaches the network.
# Usage: bash tests/setup_runtime.sh   (AT_TEST_PLUGIN_DATA picks the folder)
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export AT_RUNTIME_DIR="${AT_TEST_PLUGIN_DATA:-$HOME/.cache/at-test-plugin-data}"
# tests/conftest.py gives every test process this npm cache, so npx finds jscpd here.
export npm_config_cache="$AT_RUNTIME_DIR/npm"
RUN="$REPO/at/scripts/run.sh"

bash "$RUN" "$REPO/at/scripts/warm.py"
bash "$RUN" "$REPO/at/hooks/clean-gate/gate.py" --help > /dev/null

# The harness pins vale, jscpd and universalmutator; fetch each through the harness's own uvx and npx.
tools="$(mktemp -d)"
trap 'rm -rf "$tools"' EXIT
cat > "$tools/warm_tools.py" <<PY
import importlib.util
import sys

spec = importlib.util.spec_from_file_location("harness", "$REPO/at/hooks/harness/harness.py")
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)
runs = {
    "vale": harness.uvx(harness.VALE, "vale", "--version"),
    "jscpd": harness.npx("-y", harness.JSCPD, "--version"),
    "universalmutator": harness.uvx(harness.MUTATOR, "mutate", "--help"),
}
failed = [name for name, done in runs.items() if done.returncode != 0]
print("test tools ready" if not failed else f"could not fetch: {failed}")
sys.exit(1 if failed else 0)
PY
bash "$RUN" "$tools/warm_tools.py"
