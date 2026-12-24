import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "plugins/template/skills/tasks/loading/scripts/session.py"
)
LISTING = (
    "- rust:testing: Use when writing Rust tests.\n"
    "- rust:naming\n"
    "- ship-local (ship): Commit and push.\nTRIGGER when asked."
)


def run(*arguments: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, arguments)],
        capture_output=True,
        text=True,
        check=False,
    )


def said(role: str, *blocks: dict[str, Any], **fields: Any) -> dict[str, Any]:
    return {"type": role, "message": {"content": list(blocks)}, **fields}


def call(tool: str, call_id: str = "call", **given: str) -> dict[str, Any]:
    return {"type": "tool_use", "id": call_id, "name": tool, "input": given}


@pytest.fixture
def transcript(tmp_path: Path) -> Path:
    refusal = {"type": "tool_result", "tool_use_id": "refused", "is_error": True}
    path = tmp_path / "session.jsonl"
    path.write_text(
        "\n".join(
            json.dumps(record)
            for record in (
                {
                    "type": "user",
                    "cwd": "/old/repo",
                    "message": {"content": "Write the parser"},
                },
                said("user", {"type": "text", "text": "in /old/repo/src"}),
                {
                    "type": "attachment",
                    "attachment": {"type": "skill_listing", "content": LISTING},
                },
                {
                    "type": "api-request-shape",
                    "shape": {"system": [{"type": "text", "text": "Always rule"}]},
                },
                said("assistant", call("Bash", command="echo 'fn a(){}' > a.rs")),
                said("assistant", call("Skill", "refused", skill="rust:naming")),
                said("user", refusal),
                said("assistant", call("Skill", skill="rust:testing")),
                said(
                    "assistant", call("Bash", command="cat /p/skills/testing/SKILL.md")
                ),
                {"type": "system", "subtype": "compact_boundary"},
            )
        ),
        encoding="utf-8",
    )
    return path


def test_show_reports_how_each_skill_was_listed(transcript: Path) -> None:
    shown = run("show", transcript, "rust:testing", "rust:naming", "rust:errors").stdout

    assert "LISTED 3 skills, 1 without a description" in shown
    assert "rust:testing: Use when writing Rust tests." in shown
    assert "rust:naming: name only, description dropped" in shown
    assert "rust:errors: not in this listing" in shown


def test_show_places_openings_among_prompts_and_compactions(transcript: Path) -> None:
    lines = run("show", transcript, "rust:testing").stdout.splitlines()

    assert [line.split()[0] for line in lines] == ["1", "2", "3", "3", "8", "9", "10"]
    assert "USER Write the parser" in lines[0]
    assert "OPENED rust:testing" in lines[4]
    assert "NAMED IN Bash: /p/skills/testing/SKILL.md" in lines[5]
    assert "COMPACTED" in lines[6]


def test_show_reports_a_skill_that_failed_to_open(transcript: Path) -> None:
    shown = run("show", transcript, "rust:naming").stdout

    assert "FAILED to open rust:naming" in shown
    assert "OPENED" not in shown


def test_show_with_calls_includes_a_file_written_by_a_shell(transcript: Path) -> None:
    assert "a.rs" not in run("show", transcript, "rust:testing").stdout
    assert "a.rs" in run("show", transcript, "rust:testing", "--calls").stdout


def test_instructions_prints_the_recorded_system_prompt(transcript: Path) -> None:
    assert run("instructions", transcript).stdout == "Always rule\n"


def test_cut_moves_the_conversation_before_the_line_to_the_new_folder(
    transcript: Path, tmp_path: Path
) -> None:
    copy = tmp_path / "copy.jsonl"
    clone = tmp_path / "clone"

    assert run("cut", transcript, 5, copy, clone).returncode == 0
    kept = [json.loads(line) for line in copy.read_text("utf-8").splitlines()]
    assert [record["type"] for record in kept] == ["user", "user", "attachment"]
    assert kept[0]["cwd"] == str(clone.resolve())
    text = kept[1]["message"]["content"][0]["text"]
    assert text == f"in {clone.resolve()}/src"
    assert len({record["sessionId"] for record in kept}) == 1


@pytest.mark.parametrize("text", ["", "not JSON", '{"type": "session_meta"}'])
def test_show_refuses_what_is_not_a_claude_code_session(
    tmp_path: Path, text: str
) -> None:
    path = tmp_path / "other.jsonl"
    path.write_text(text, encoding="utf-8")

    refused = run("show", path)

    assert refused.returncode == 1
    assert refused.stderr.startswith("session: ")
