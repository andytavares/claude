import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import sealed_env

SKILL = Path(__file__).parent.parent / "at/skills/implement"
DATA_BLOCK = re.compile(
    r'(<script type="application/json" id="rollout">).*?(</script>)', re.DOTALL
)


def step(**changes):
    return {
        "id": "migrate",
        "title": "Add the orders index",
        "who": "you",
        "where": "/repos/shop",
        "commands": ["psql shop < migrations/007_orders_index.sql"],
        "expect": "CREATE INDEX",
        "ifNot": "Stop and read the error.",
        **changes,
    }


def rollout(**changes):
    return {
        "url": "",
        "ask": "make the orders page fast",
        "ticket": None,
        "repo": "acme/shop",
        "prs": [],
        "steps": [step()],
        **changes,
    }


def check(tmp_path, data):
    """Fill the real template with this data, and check the page."""
    block = json.dumps(data).replace("<", "\\u003c")
    template = (SKILL / "rollout.html").read_text()
    return check_page(tmp_path, DATA_BLOCK.sub(lambda m: m[1] + block + m[2], template))


def check_page(tmp_path, html):
    page = tmp_path / "rollout.html"
    page.write_text(html)
    return subprocess.run(
        [sys.executable, str(SKILL / "check_rollout.py"), str(page)],
        capture_output=True,
        text=True,
        check=False,
        env=sealed_env(tmp_path),
    )


def test_a_complete_page_passes(tmp_path):
    agent_step = step(id="deploy", who="agent", prompt="Run the deploy.")
    done = check(tmp_path, rollout(steps=[step(), agent_step]))
    assert (done.returncode, done.stdout) == (0, "")


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"ask": " "}, "the ask is missing"),
        ({"steps": [step(), step()]}, "migrate: two steps have this id"),
        (
            {"steps": [step(commands=["git fetch", "gh pr merge <pr-number>"])]},
            "migrate: fill in <pr-number>",
        ),
        ({"steps": [step(who="agent")]}, "migrate: an agent step needs a prompt"),
    ],
)
def test_a_fault_is_named(tmp_path, changes, message):
    done = check(tmp_path, rollout(**changes))
    assert (done.returncode, done.stdout) == (1, message + "\n")


def test_the_unfilled_template_fails(tmp_path):
    done = check_page(tmp_path, (SKILL / "rollout.html").read_text())
    assert done.returncode == 1
    assert "the ask is missing" in done.stdout
