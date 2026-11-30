import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "at/hooks/shared"))
from transcript import HAND_OFF, handed_off, watch_turn


def write(tmp_path, *messages):
    """A transcript with one line per (role, content) pair."""
    path = tmp_path / "session.jsonl"
    path.write_text(
        "\n".join(
            json.dumps({"type": role, "message": {"role": role, "content": content}})
            for role, content in messages
        )
    )
    return str(path)


def text(value):
    return [{"type": "text", "text": value}]


def tool_result():
    return [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]


TYPED_TEND = (
    "<command-name>/steward</command-name>\n<command-args>--tend</command-args>"
)


def test_a_tend_prompt_is_a_watch_turn(tmp_path):
    for prompt in ("/steward --tend", TYPED_TEND):
        path = write(tmp_path, ("user", prompt), ("assistant", text("Checked.")))
        assert watch_turn(path)


def test_a_tool_result_after_the_tend_prompt_keeps_the_watch_turn(tmp_path):
    path = write(
        tmp_path,
        ("user", "/steward --tend"),
        ("assistant", text("Reading checks.")),
        ("user", tool_result()),
    )
    assert watch_turn(path)


def test_a_later_typed_prompt_ends_the_watch_turn(tmp_path):
    path = write(tmp_path, ("user", "/steward --tend"), ("user", "fix the readme too"))
    assert not watch_turn(path)


def test_typed_steward_without_tend_is_not_a_watch_turn(tmp_path):
    path = write(tmp_path, ("user", "<command-name>/steward</command-name>"))
    assert not watch_turn(path)


def test_a_missing_transcript_is_not_a_watch_turn():
    assert not watch_turn("")
    assert not handed_off("")


def test_handed_off_when_the_last_reply_ends_with_the_hand_off_line(tmp_path):
    reply = f"Draft PR: https://github.com/o/r/pull/1\n\n{HAND_OFF}\n"
    path = write(
        tmp_path, ("user", "/at:implement --ship x"), ("assistant", text(reply))
    )
    assert handed_off(path)


def test_not_handed_off_when_the_line_is_only_quoted_mid_reply(tmp_path):
    reply = f"The skill ends with `{HAND_OFF}` when ship mode is on.\nDone."
    path = write(tmp_path, ("assistant", text(reply)))
    assert not handed_off(path)


def test_only_the_last_reply_counts_for_the_hand_off(tmp_path):
    path = write(
        tmp_path,
        ("assistant", text(HAND_OFF)),
        ("user", "now also fix the tests"),
        ("assistant", text("Fixed.")),
    )
    assert not handed_off(path)


def test_a_blank_or_half_written_line_is_skipped(tmp_path):
    path = tmp_path / "session.jsonl"
    tend = json.dumps({"message": {"role": "user", "content": "/steward --tend"}})
    path.write_text(f'{tend}\n\n{{"message": {{"role": "assist')
    assert watch_turn(str(path))
    assert not handed_off(str(path))


def test_a_user_message_with_no_content_is_not_a_prompt(tmp_path):
    path = write(tmp_path, ("user", "/steward --tend"), ("user", None))
    assert watch_turn(path)
