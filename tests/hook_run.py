import json
import subprocess
import sys


def run_stop_hook(hook_path, payload, env, **options):
    """Run a Stop hook script on a payload. Return its JSON answer, or None when it printed nothing."""
    done = subprocess.run(
        [sys.executable, str(hook_path)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        check=False,
        env=env,
        **options,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout) if done.stdout.strip() else None
