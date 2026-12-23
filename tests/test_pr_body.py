import json
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).parent.parent / "at/hooks/pr-body/check.py"

GOOD_BODY = (
    "The VCR step pulls postgres before tests run.\n\n"
    "## Reviewer notes\n"
    "- Merge danger: two-way door. Not breaking: only the VCR step changes.\n"
    "- Not verified: none. Build 340244 ran the VCR step and it passed.\n"
)


def run_hook(command, tool_name="Bash", cwd=None):
    hook = json.dumps({"tool_name": tool_name, "tool_input": {"command": command}})
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=hook,
        capture_output=True,
        text=True,
        cwd=cwd,
        check=False,
    )


def heredoc_create(body):
    return f"gh pr create --draft --title t --body \"$(cat <<'EOF'\n{body}EOF\n)\""


def test_complete_body_passes():
    assert run_hook(heredoc_create(GOOD_BODY)).returncode == 0


def test_unchecked_step_handed_to_the_user_is_blocked():
    body = (
        GOOD_BODY
        + "\n## Manual Test Plan\n1. [ ] Confirm the cache rule exists in eng.\n"
    )
    done = run_hook(heredoc_create(body))
    assert done.returncode == 2
    assert "Confirm the cache rule exists in eng." in done.stderr


def test_unchecked_step_marked_unverified_passes():
    body = GOOD_BODY + "- [ ] [UNVERIFIED INFORMATION] Laptop pull: no laptop in CI.\n"
    assert run_hook(heredoc_create(body)).returncode == 0


def test_missing_not_verified_bullet_is_blocked():
    body = GOOD_BODY.replace(
        "- Not verified: none. Build 340244 ran the VCR step and it passed.\n", ""
    )
    done = run_hook(heredoc_create(body))
    assert done.returncode == 2
    assert "Not verified:" in done.stderr


def test_missing_merge_danger_is_blocked():
    body = GOOD_BODY.replace(
        "- Merge danger: two-way door. Not breaking: only the VCR step changes.\n", ""
    )
    done = run_hook(heredoc_create(body))
    assert done.returncode == 2
    assert "Merge danger:" in done.stderr


def test_merge_danger_without_breaking_verdict_is_blocked():
    body = GOOD_BODY.replace(
        "Not breaking: only the VCR step changes.", "Revert to undo."
    )
    done = run_hook(heredoc_create(body))
    assert done.returncode == 2
    assert "BREAKING" in done.stderr


def test_short_unverified_label_is_blocked():
    body = GOOD_BODY + "[UNVERIFIED] the cache fills on demand.\n"
    done = run_hook(heredoc_create(body))
    assert done.returncode == 2
    assert "[UNVERIFIED INFORMATION]" in done.stderr


def test_labels_and_steps_inside_inline_code_are_mentions():
    body = GOOD_BODY + "It blocks the short `[UNVERIFIED]` label and ` - [ ] steps`.\n"
    assert run_hook(heredoc_create(body)).returncode == 0


def test_body_file_is_read(tmp_path):
    (tmp_path / "body.md").write_text(
        GOOD_BODY + "- [ ] Run the Go tests on a laptop.\n"
    )
    done = run_hook("gh pr create --draft --title t --body-file body.md", cwd=tmp_path)
    assert done.returncode == 2
    assert "Run the Go tests on a laptop." in done.stderr


@pytest.mark.parametrize(
    "command",
    [
        "gh pr edit 12 --add-label ci",
        "gh pr view 12 --json body",
        "git commit -m '- [ ] not a PR body'",
        "echo 'gh pr create --body x'",
    ],
)
def test_commands_without_a_pr_body_are_ignored(command):
    assert run_hook(command).returncode == 0


def test_edit_with_a_body_is_checked():
    done = run_hook("gh pr edit 12 --body 'Fixes the step. - [ ] Check it in CI.'")
    assert done.returncode == 2


def test_other_tools_are_ignored():
    assert run_hook(heredoc_create("- [ ] x\n"), tool_name="Read").returncode == 0


THREE = "One. Two. Three."


@pytest.mark.parametrize(
    "opening, blocked",
    [(THREE, False), (THREE + " Four.", True)],
    ids=["three-sentences-pass", "four-sentences-blocked"],
)
def test_an_opening_paragraph_is_capped_at_three_sentences(opening, blocked):
    body = opening + "\n\nThe fix is one line.\n\n" + GOOD_BODY.split("\n\n", 1)[1]
    done = run_hook(heredoc_create(body))
    assert (done.returncode == 2) is blocked
    assert ("at most 3 sentences" in done.stderr) is blocked


def test_the_second_paragraph_is_capped_at_three_sentences():
    body = (
        "The step pulls postgres.\n\nFixes: https://linear.app/x/issue/DEP-1\n\n"
        "One. Two. Three. Four.\n\n" + GOOD_BODY.split("\n\n", 1)[1]
    )
    done = run_hook(heredoc_create(body))
    assert done.returncode == 2
    assert "Paragraph 2" in done.stderr


@pytest.mark.parametrize(
    "extra, blocked",
    [(4, False), (5, True)],
    ids=["six-bullets-pass", "seven-bullets-blocked"],
)
def test_reviewer_notes_are_capped_at_six_bullets(extra, blocked):
    body = GOOD_BODY + "".join(f"- Risk {n}.\n" for n in range(extra))
    done = run_hook(heredoc_create(body))
    assert (done.returncode == 2) is blocked
    assert ("at most 6 bullets" in done.stderr) is blocked
