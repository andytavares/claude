import functools
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import pytest

RUN_SH = Path(__file__).parent.parent / "at/scripts/run.sh"
# One runtime folder for the whole run, filled by tests/setup_runtime.sh, so no test downloads.
SHARED_RUNTIME = Path(
    os.environ.get("AT_TEST_PLUGIN_DATA", Path.home() / ".cache/at-test-plugin-data")
)
UV_VERSION = re.search(r"^UV_VERSION=(\S+)$", RUN_SH.read_text(), re.MULTILINE).group(1)
PLUGIN_UV_DIR = SHARED_RUNTIME / "uv" / UV_VERSION
NPM_CACHE = SHARED_RUNTIME / "npm"
PROBE = (
    "import json, os\n"
    "names = ('AT_UV', 'AT_PYTHON', 'AT_NODE_PACKAGE', 'UV_CACHE_DIR', 'UV_PYTHON_INSTALL_DIR', 'UV_TOOL_DIR')\n"
    "print(json.dumps({name: os.environ[name] for name in names}))\n"
)


def pytest_sessionstart(session):
    needed = (PLUGIN_UV_DIR / "uv", SHARED_RUNTIME / "python", NPM_CACHE)
    if not all(path.exists() for path in needed):
        pytest.exit(
            f"plugin runtime missing in {SHARED_RUNTIME}: run: bash tests/setup_runtime.sh",
            returncode=1,
        )


@functools.cache
def plugin_runtime_env():
    """The uv, Python and Node settings run.sh gives a hook, read from run.sh itself."""
    with tempfile.TemporaryDirectory() as home:
        probe = Path(home) / "probe.py"
        probe.write_text(PROBE)
        done = subprocess.run(
            ["bash", str(RUN_SH), str(probe)],
            capture_output=True,
            text=True,
            check=True,
            env={
                "HOME": home,
                "PATH": "/usr/bin:/bin",
                "AT_RUNTIME_DIR": str(SHARED_RUNTIME),
            },
        )
    return json.loads(done.stdout)


def sealed_env(home, *path_dirs):
    """An environment for a test process that shares nothing with the developer's shell."""
    return {
        **plugin_runtime_env(),
        "HOME": str(home),
        "PATH": os.pathsep.join(
            [*map(str, path_dirs), str(PLUGIN_UV_DIR), "/usr/bin", "/bin"]
        ),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
        "npm_config_cache": str(NPM_CACHE),
        "TZ": "UTC",
    }
