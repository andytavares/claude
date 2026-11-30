"""Run git in a repo. Shared by the clean-code gate and the reviewer."""

import subprocess


def git(root, *args):
    done = subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, check=False
    )
    return done.stdout if done.returncode == 0 else None
