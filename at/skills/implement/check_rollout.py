#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
"""Check the data block of a filled rollout.html. Exit 1 and print one line per fault."""

import json
import re
import sys
from collections import Counter
from pathlib import Path

DATA_BLOCK = re.compile(
    r'<script type="application/json" id="rollout">(.*?)</script>', re.DOTALL
)
TITLE = re.compile(r"<title>(.*?)</title>")
TEMPLATE_TEXT = re.compile(r'FILL_IN[^"]*')
# The lookarounds let shell redirections through: <<EOF > file, <in.sql >log, <in.sql 2>/dev/null.
BLANK = re.compile(r"(?<!<)<[A-Za-z][^<>]*(?<!\s)(?<!\s\d)>(?!\w)")


def step_problems(step):
    found = [
        f"{step['id']}: fill in {blank}"
        for command in step["commands"]
        for blank in BLANK.findall(command)
    ]
    if step["who"] == "agent" and not step.get("prompt"):
        found.append(f"{step['id']}: an agent step needs a prompt")
    return found


def rollout_problems(rollout):
    found = [] if rollout["ask"].strip() else ["the ask is missing"]
    found += [] if rollout["steps"] else ["the steps are missing"]
    ids = Counter(step["id"] for step in rollout["steps"])
    found += [f"{name}: two steps have this id" for name, n in ids.items() if n > 1]
    for step in rollout["steps"]:
        found += step_problems(step)
    return found


def main():
    page = Path(sys.argv[1]).read_text()
    title, data = TITLE.search(page).group(1), DATA_BLOCK.search(page).group(1)
    found = [f"fill in: {text}" for text in TEMPLATE_TEXT.findall(f'{title}"{data}')]
    found += rollout_problems(json.loads(data))
    for line in found:
        print(line)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
