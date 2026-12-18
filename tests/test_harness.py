import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import sealed_env

HARNESS = Path(__file__).parent.parent / "at/hooks/harness/harness.py"
spec = importlib.util.spec_from_file_location("harness", HARNESS)
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)

WORDY = (
    "In order to comprehensively address the underlying architectural considerations "
    "that you raised, it is worth noting that the implementation leverages a robust, "
    "holistic abstraction layer which seamlessly encapsulates the persistence semantics."
)
SOURCE = "def total(prices, discount):\n    subtotal = sum(prices)\n    if subtotal > 100:\n        return subtotal - discount\n    return subtotal\n"
WEAK = "from pricing import total\nassert total([10, 20], 5) is not None\n"
STRONG = "from pricing import total\nassert total([60, 40], 5) == 100\nassert total([61, 40], 5) == 96\nassert total([], 5) == 0\n"


def git(repo, *args):
    done = subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
        env=sealed_env(repo),
    )
    return done.stdout


def make_repo(tmp_path):
    remote, repo = tmp_path / "remote.git", tmp_path / "repo"
    git(tmp_path, "init", "-q", "--bare", "-b", "trunk", str(remote))
    repo.mkdir()
    git(repo, "init", "-q", "-b", "trunk")
    git(repo, "remote", "add", "upstream", str(remote))
    (repo / "README.md").write_text("# repo\n")
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
    git(repo, "push", "-q", "upstream", "trunk")
    git(repo, "remote", "set-head", "upstream", "-a")
    git(repo, "checkout", "-q", "-b", "feature")
    return repo


def configure(home, repo, text):
    found = subprocess.run(
        ["bash", str(harness.PLUGIN / "skills/glossary/path.sh")],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
        env=sealed_env(home),
    )
    directory = Path(found.stdout.strip())
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "harness.toml").write_text(text)


def pricing_repo(tmp_path, check):
    """A repo with pricing.py and a test of it, set up for can-fail."""
    repo = make_repo(tmp_path)
    configure(
        tmp_path,
        repo,
        'test = "python3 checks/pricing_check.py"\ntests = ["checks/*"]\n',
    )
    write_pricing(repo, check)
    return repo


def write_pricing(repo, check):
    (repo / "checks").mkdir()
    (repo / "pricing.py").write_text(SOURCE)
    (repo / "checks/pricing_check.py").write_text(
        "import sys; sys.path.insert(0, '.')\n" + check
    )


def run(check, repo, call):
    return subprocess.run(
        [sys.executable, str(HARNESS), check],
        cwd=repo,
        input=json.dumps(call),
        capture_output=True,
        text=True,
        check=False,
        env=sealed_env(repo.parent),
    )


VQL_FILTER = (
    "(costs.provider = 'aws' AND costs.account_id = '340433579684' AND "
    "costs.service = 'AmazonEC2' AND costs.usage_unit = 'Hours' AND "
    "tags.name = 'aws:autoscaling:groupName' AND tags.value LIKE 'buildkite-agent-%')"
)
TOOL_CALLS_WITH_LONG_TEXT = [
    {
        "tool_name": "Bash",
        "tool_input": {"command": f"git commit -m {json.dumps(WORDY)}"},
    },
    {
        "tool_name": "Bash",
        "tool_input": {"command": f"cat > notes.md <<'EOF'\n{WORDY}\nEOF"},
    },
    {"tool_name": "mcp__vantage__query-costs", "tool_input": {"filter": VQL_FILTER}},
    {"tool_name": "AskUserQuestion", "tool_input": {"question": WORDY}},
    {"tool_name": "Agent", "tool_input": {"prompt": WORDY}},
]


@pytest.mark.parametrize("check_replies", [False, True])
@pytest.mark.parametrize("call", TOOL_CALLS_WITH_LONG_TEXT)
def test_prose_never_checks_a_tool_call(call, check_replies):
    before_tool = {"hook_event_name": "PreToolUse", **call}
    assert harness.texts_to_check(before_tool, {"check_replies": check_replies}) == []


def test_prose_checks_the_reply_at_stop_by_default():
    stop = {"hook_event_name": "Stop", "last_assistant_message": WORDY}
    assert harness.texts_to_check(stop, {}) == [WORDY]
    assert harness.texts_to_check(stop, {"check_replies": True}) == [WORDY]


def test_prose_skips_the_reply_when_check_replies_is_off():
    stop = {"hook_event_name": "Stop", "last_assistant_message": WORDY}
    assert harness.texts_to_check(stop, {"check_replies": False}) == []


def test_rules_block_matching_edit(tmp_path):
    repo = make_repo(tmp_path)
    configure(
        tmp_path,
        repo,
        '[[rule]]\nname = "no-sleep"\nglobs = ["*_spec.*"]\npattern = "sleep"\nmessage = "Wait on a condition."\n',
    )
    call = {
        "tool_name": "Edit",
        "tool_input": {"file_path": str(repo / "a_spec.rb"), "new_string": "sleep 1\n"},
    }
    done = run("rules", repo, call)
    assert (done.returncode, done.stderr.strip()) == (
        2,
        "[no-sleep] Wait on a condition.",
    )


def test_rules_ignore_files_outside_globs(tmp_path):
    repo = make_repo(tmp_path)
    configure(
        tmp_path,
        repo,
        '[[rule]]\nname = "no-sleep"\nglobs = ["*_spec.*"]\npattern = "sleep"\nmessage = "m"\n',
    )
    call = {
        "tool_name": "Edit",
        "tool_input": {"file_path": str(repo / "worker.rb"), "new_string": "sleep 1\n"},
    }
    assert run("rules", repo, call).returncode == 0


def test_checks_stay_silent_outside_a_git_repo(tmp_path):
    call = {"tool_name": "AskUserQuestion", "tool_input": {"question": "Which one?"}}
    for check in ("rules", "copies", "can-fail", "prose"):
        done = run(check, tmp_path, call)
        assert (done.returncode, done.stdout) == (0, "")


def test_can_fail_reports_not_measured_without_settings(tmp_path):
    repo = make_repo(tmp_path)
    (repo / "pricing.py").write_text(SOURCE)
    done = run("can-fail", repo, edits(tmp_path, repo, "pricing.py"))
    assert done.returncode == 0
    assert (
        "can-fail not measured: set test and tests"
        in json.loads(done.stdout)["systemMessage"]
    )


def test_can_fail_reports_not_measured_when_tests_fail_on_current_code(tmp_path):
    repo = make_repo(tmp_path)
    (repo / "pricing.py").write_text(SOURCE)
    configure(tmp_path, repo, 'test = "false"\ntests = ["checks/*"]\n')
    done = run("can-fail", repo, edits(tmp_path, repo, "pricing.py"))
    assert "fails in a fresh worktree" in json.loads(done.stdout)["systemMessage"]


def test_can_fail_blocks_weak_test_and_leaves_tree_unchanged(tmp_path):
    repo = pricing_repo(tmp_path, WEAK)
    done = run("can-fail", repo, edits(tmp_path, repo, "pricing.py"))
    assert done.returncode == 2
    assert "planted bugs passed" in done.stderr
    assert (repo / "pricing.py").read_text() == SOURCE
    assert git(repo, "worktree", "list").count("\n") == 1


def test_can_fail_passes_boundary_tests(tmp_path):
    repo = pricing_repo(tmp_path, STRONG)
    assert run("can-fail", repo, edits(tmp_path, repo, "pricing.py")).returncode == 0


@pytest.mark.parametrize("check", ["copies", "can-fail", "prose"])
def test_every_check_skips_a_repeat_stop(tmp_path, check):
    repo = make_repo(tmp_path)
    call = {"hook_event_name": "Stop", "stop_hook_active": True}
    assert run(check, repo, call).stdout == ""


def test_copies_reports_not_measured_without_npx(tmp_path):
    repo = make_repo(tmp_path)
    (repo / "pricing.py").write_text(SOURCE)
    without_node = {
        name: value
        for name, value in sealed_env(tmp_path).items()
        if name != "AT_NODE_PACKAGE"
    }
    env = {**without_node, "PATH": "/usr/bin:/bin"}
    call = json.dumps(edits(tmp_path, repo, "pricing.py"))
    done = subprocess.run(
        [sys.executable, str(HARNESS), "copies"],
        cwd=repo,
        input=call,
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    assert done.returncode == 0
    assert (
        "copies not measured: jscpd failed: not found: npx"
        in json.loads(done.stdout)["systemMessage"]
    )


CLONE = "def one():\n    total = 0\n    for item in range(10):\n        total += item * 2\n        print(total, item)\n    return total\n"


def edits(tmp_path, repo, *names):
    """A Stop call whose session wrote each of `names` in `repo` with the Write tool."""
    blocks = [
        {
            "type": "tool_use",
            "id": f"t{i}",
            "name": "Write",
            "input": {"file_path": str(repo / name)},
        }
        for i, name in enumerate(names)
    ]
    path = tmp_path / "session.jsonl"
    path.write_text(
        json.dumps({"message": {"role": "assistant", "content": blocks}}) + "\n"
    )
    return {"hook_event_name": "Stop", "transcript_path": str(path)}


def test_stop_checks_do_nothing_when_the_session_edited_no_file(tmp_path):
    repo = make_repo(tmp_path)
    # A command, not an edit tool, wrote this file during the session.
    (repo / "plan-out.log").write_text(CLONE + CLONE)
    for check in ("copies", "can-fail"):
        done = run(check, repo, edits(tmp_path, repo))
        assert (done.returncode, done.stdout, done.stderr) == (0, "", ""), check


def test_stop_checks_skip_a_turn_after_an_earlier_turn_edited_a_file(tmp_path):
    repo = make_repo(tmp_path)
    (repo / "copied.py").write_text(CLONE + CLONE)
    call = edits(tmp_path, repo, "copied.py")
    earlier = Path(call["transcript_path"]).read_text()
    question = {
        "origin": {"kind": "human"},
        "message": {"role": "user", "content": "why?"},
    }
    Path(call["transcript_path"]).write_text(earlier + json.dumps(question) + "\n")
    for check in ("copies", "can-fail"):
        done = run(check, repo, call)
        assert (done.returncode, done.stdout, done.stderr) == (0, "", ""), check


def test_copies_ignores_clones_in_files_the_session_did_not_edit(tmp_path):
    repo = make_repo(tmp_path)
    # Untracked clones that jscpd marks as new, in files the session never touched.
    (repo / "first.py").write_text(CLONE)
    (repo / "second.py").write_text(CLONE)
    (repo / "notes.md").write_text("# notes\n")
    done = run("copies", repo, edits(tmp_path, repo, "notes.md"))
    assert done.returncode == 0, done.stderr


def test_copies_reports_only_the_clone_the_session_adds(tmp_path):
    repo = make_repo(tmp_path)
    git(repo, "checkout", "-q", "trunk")
    (repo / "first.py").write_text(CLONE)
    (repo / "second.py").write_text(CLONE)
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "old clone")
    git(repo, "push", "-q", "upstream", "trunk")
    git(repo, "checkout", "-q", "-b", "work")
    (repo / "third.py").write_text(CLONE)
    done = run("copies", repo, edits(tmp_path, repo, "third.py"))
    assert done.returncode == 2
    assert "third.py" in done.stderr
    assert "first.py:1-6 ~ second.py:1-6" not in done.stderr


def test_can_fail_copies_ignored_files_the_tests_need(tmp_path):
    repo = make_repo(tmp_path)
    configure(
        tmp_path,
        repo,
        'test = "test -f local.env && python3 checks/pricing_check.py"\n'
        'tests = ["checks/*"]\ncopy_ignored = ["local.env"]\n',
    )
    (repo / ".gitignore").write_text("local.env\n")
    (repo / "local.env").write_text("KEY=1\n")
    write_pricing(repo, STRONG)
    done = run("can-fail", repo, edits(tmp_path, repo, "pricing.py"))
    assert (done.returncode, done.stdout) == (0, "")


def test_gates_write_no_file_into_the_repo(tmp_path):
    repo = pricing_repo(tmp_path, WEAK)
    before = git(repo, "status", "--short", "--ignored")
    for check in ("copies", "can-fail"):
        run(check, repo, edits(tmp_path, repo, "pricing.py"))
    assert git(repo, "status", "--short", "--ignored") == before


def test_can_fail_skips_a_watch_turn(tmp_path):
    repo = make_repo(tmp_path)
    (repo / "pricing.py").write_text(SOURCE)
    path = tmp_path / "watch.jsonl"
    tend = {"message": {"role": "user", "content": "/steward --tend"}}
    path.write_text(json.dumps(tend))
    call = {"hook_event_name": "Stop", "transcript_path": str(path)}
    # Without a harness.toml, can-fail says "not measured" on any other stop.
    assert (
        "not measured"
        in run("can-fail", repo, edits(tmp_path, repo, "pricing.py")).stdout
    )
    assert run("can-fail", repo, call).stdout == ""
