"""Read the content blocks of a session transcript. Shared by the pr-checks and reviewer hooks."""

import json


def blocks_of(path):
    with open(path, encoding="utf-8") as transcript:
        for line in transcript:
            content = (json.loads(line).get("message") or {}).get("content")
            if isinstance(content, list):
                yield from (block for block in content if isinstance(block, dict))
