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


def check(tmp_path, data, title="Rollout: shop, fast orders page"):
    """Fill the real template with this data, and check the page."""
    block = json.dumps(data).replace("<", "\\u003c")
    page = (SKILL / "rollout.html").read_text()
    page = DATA_BLOCK.sub(lambda m: m[1] + block + m[2], page)
    page = re.sub("<title>.*</title>", f"<title>{title}</title>", page)
    return check_page(tmp_path, page)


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
        ({"steps": []}, "the steps are missing"),
        ({"repo": "FILL_IN owner/name"}, "fill in: FILL_IN owner/name"),
        ({"steps": [step(who="agent")]}, "migrate: an agent step needs a prompt"),
    ],
)
def test_a_fault_is_named(tmp_path, changes, message):
    done = check(tmp_path, rollout(**changes))
    assert (done.returncode, done.stdout) == (1, message + "\n")


def test_an_unfilled_title_is_named(tmp_path):
    done = check(tmp_path, rollout(), title="Rollout: FILL_IN ticket key")
    assert (done.returncode, done.stdout) == (1, "fill in: FILL_IN ticket key\n")


@pytest.mark.parametrize(
    "blank", ["<PR #>", "<number|url>", "<host.name>", "<your-org/repo>"]
)
def test_a_blank_in_a_command_is_named(tmp_path, blank):
    done = check(tmp_path, rollout(steps=[step(commands=[f"open https://{blank}/"])]))
    assert (done.returncode, done.stdout) == (1, f"migrate: fill in {blank}\n")


@pytest.mark.parametrize(
    "command",
    [
        "cat <<EOF > config.yml",
        "mysql shop <dump.sql >log",
        "mysql shop <dump.sql 2>/dev/null",
    ],
)
def test_a_shell_redirection_is_not_a_blank(tmp_path, command):
    done = check(tmp_path, rollout(steps=[step(commands=[command])]))
    assert (done.returncode, done.stdout) == (0, "")
