import json
from pathlib import Path

from conftest import sealed_env
from hook_run import run_stop_hook
from test_harness import git, make_repo

HOOK = Path(__file__).parent.parent / "at/hooks/reviewer/reviewer.py"


def commit_file(repo, name, text):
    (repo / name).write_text(text)
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", name)


def transcript(tmp_path, *calls):
    """A session transcript with one tool call per (tool name, input) pair."""
    lines = [
        {
            "message": {
                "content": [
                    {"type": "tool_use", "id": f"t{i}", "name": name, "input": args}
                ]
            }
        }
        for i, (name, args) in enumerate(calls)
    ]
    path = tmp_path / "session.jsonl"
    path.write_text("\n".join(json.dumps(line) for line in lines))
    return path


def fake_claude(tmp_path, answer):
    """A fake claude that records its arguments and stdin, then prints `answer` as its JSON result."""
    script = tmp_path / "bin/claude"
    script.parent.mkdir()
    (tmp_path / "answer.json").write_text(json.dumps(answer))
    script.write_text(
        "#!/bin/sh\n"
        f'printf "%s\\n" "$@" > "{tmp_path}/claude-args"\n'
        f'cat > "{tmp_path}/claude-stdin"\n'
        f'cat "{tmp_path}/answer.json"\n'
    )
    script.chmod(0o755)
    return sealed_env(tmp_path, script.parent)


def run_hook(repo, hook, env):
    return run_stop_hook(HOOK, hook, cwd=repo, env=env)


def stop(path):
    return {"transcript_path": str(path), "stop_hook_active": False}


def verdict(ok, reason=""):
    return {"structured_output": {"ok": ok, "reason": reason}}


def test_no_review_when_the_session_edited_no_file(tmp_path):
    repo = make_repo(tmp_path)
    commit_file(repo, "app.py", "x = 1\n")
    env = fake_claude(tmp_path, verdict(False, "app.py:1 - delete"))
    path = transcript(
        tmp_path,
        ("Bash", {"command": "ls"}),
        ("Read", {"file_path": str(repo / "app.py")}),
    )
    assert run_hook(repo, stop(path), env) is None
    assert not (tmp_path / "claude-args").exists()


def test_no_review_when_the_session_edited_files_only_outside_the_repo(tmp_path):
    repo = make_repo(tmp_path)
    env = fake_claude(tmp_path, verdict(False, "x"))
    path = transcript(
        tmp_path, ("Write", {"file_path": str(tmp_path / "notes.md"), "content": "n"})
    )
    assert run_hook(repo, stop(path), env) is None
    assert not (tmp_path / "claude-args").exists()


def test_reviews_only_the_files_this_session_edited(tmp_path):
    repo = make_repo(tmp_path)
    commit_file(repo, "mine.py", "def add(a, b):\n    return a + b\n")
    commit_file(repo, "theirs.py", "y = 2\n")
    env = fake_claude(tmp_path, verdict(True))
    path = transcript(
        tmp_path,
        (
            "Edit",
            {"file_path": str(repo / "mine.py"), "old_string": "a", "new_string": "b"},
        ),
    )
    assert run_hook(repo, stop(path), env) is None
    sent = (tmp_path / "claude-stdin").read_text()
    assert "mine.py" in sent and "def add" in sent
    assert "theirs.py" not in sent


def test_finds_main_when_the_remote_has_no_head_ref(tmp_path):
    repo = make_repo(tmp_path)
    git(repo, "push", "-q", "upstream", "trunk:main")
    git(repo, "symbolic-ref", "-d", "refs/remotes/upstream/HEAD")
    git(repo, "update-ref", "-d", "refs/remotes/upstream/trunk")
    git(repo, "fetch", "-q", "upstream", "main")
    commit_file(repo, "mine.py", "z = 3\n")
    env = fake_claude(tmp_path, verdict(True))
    path = transcript(
        tmp_path, ("Write", {"file_path": str(repo / "mine.py"), "content": "z = 3\n"})
    )
    run_hook(repo, stop(path), env)
    # The committed change is in the diff, so the base was found without refs/remotes/upstream/HEAD.
    assert "z = 3" in (tmp_path / "claude-stdin").read_text()


def test_blocks_with_the_reviewer_reason(tmp_path):
    repo = make_repo(tmp_path)
    commit_file(repo, "mine.py", "def wrap(x):\n    return x\n")
    env = fake_claude(
        tmp_path, verdict(False, "mine.py:1 - delete wrap - it only forwards")
    )
    path = transcript(
        tmp_path, ("Write", {"file_path": str(repo / "mine.py"), "content": "c"})
    )
    answer = run_hook(repo, stop(path), env)
    assert answer == {
        "decision": "block",
        "reason": "mine.py:1 - delete wrap - it only forwards",
    }


def test_the_review_runs_without_hooks_and_without_tools(tmp_path):
    repo = make_repo(tmp_path)
    commit_file(repo, "mine.py", "q = 4\n")
    env = fake_claude(tmp_path, verdict(True))
    path = transcript(
        tmp_path, ("Write", {"file_path": str(repo / "mine.py"), "content": "c"})
    )
    run_hook(repo, stop(path), env)
    args = (tmp_path / "claude-args").read_text().split("\n")
    assert json.loads(args[args.index("--settings") + 1]) == {"disableAllHooks": True}
    assert args[args.index("--tools") + 1] == ""
    assert "--no-session-persistence" in args


def test_a_failed_review_reports_not_measured_and_lets_the_stop_through(tmp_path):
    repo = make_repo(tmp_path)
    commit_file(repo, "mine.py", "r = 5\n")
    env = fake_claude(tmp_path, {"is_error": True, "result": "Not logged in"})
    path = transcript(
        tmp_path, ("Write", {"file_path": str(repo / "mine.py"), "content": "c"})
    )
    answer = run_hook(repo, stop(path), env)
    assert answer == {"systemMessage": "reviewer not measured: Not logged in"}


def test_a_repeat_stop_goes_through_without_a_review(tmp_path):
    repo = make_repo(tmp_path)
    commit_file(repo, "mine.py", "s = 6\n")
    env = fake_claude(tmp_path, verdict(False, "x"))
    path = transcript(
        tmp_path, ("Write", {"file_path": str(repo / "mine.py"), "content": "c"})
    )
    assert run_hook(repo, {**stop(path), "stop_hook_active": True}, env) is None
    assert not (tmp_path / "claude-args").exists()


def test_a_watch_turn_goes_through_without_a_review(tmp_path):
    repo = make_repo(tmp_path)
    commit_file(repo, "app.py", "x = 1\n")
    path = transcript(tmp_path, ("Edit", {"file_path": str(repo / "app.py")}))
    tend = {"message": {"role": "user", "content": "/steward --tend"}}
    with open(path, "a") as handle:
        handle.write("\n" + json.dumps(tend))
    env = fake_claude(tmp_path, verdict(False, "remove the helper"))
    assert run_hook(repo, stop(path), env) is None
    assert not (tmp_path / "claude-args").exists()


def test_a_reason_over_five_lines_is_cut_to_the_first_five(tmp_path):
    repo = make_repo(tmp_path)
    commit_file(repo, "mine.py", "t = 7\n")
    lines = [f"mine.py:{n} - delete it - unused" for n in range(1, 8)]
    env = fake_claude(tmp_path, verdict(False, "\n".join(lines)))
    path = transcript(
        tmp_path, ("Write", {"file_path": str(repo / "mine.py"), "content": "c"})
    )
    answer = run_hook(repo, stop(path), env)
    assert answer == {"decision": "block", "reason": "\n".join(lines[:5])}
