"""Helpers for reading a shell command the Bash tool is about to run."""

import re


def mask_quoted(command):
    """Replace quoted and escaped text with Q, so only shell code is left."""
    pattern = r"'[^']*'|\"(?:\\.|[^\"\\])*\"|\\."
    return re.sub(pattern, "Q", command, flags=re.DOTALL)
