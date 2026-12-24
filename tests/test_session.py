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
    "- ship-local (ship): Commit and push. Use when:\n- reviewing: any diff"
)
NAMES = ["rust:testing", "rust:naming", "ship-local"]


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
                said(
                    "user",
                    {
                        "type": "text",
                        "text": "in\n/old/repo/src, not /old/repo-docs or /private/old/repo",
                    },
                ),
                {
                    "type": "attachment",
                    "attachment": {
                        "type": "skill_listing",
                        "content": LISTING,
                        "names": NAMES,
                    },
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
    shown = run("show", transcript, "rust:testing", "--calls").stdout
    assert "a.rs" in shown
    assert 'Bash {"command": "cat /p/skills/testing/SKILL.md"}' in shown


def test_instructions_prints_the_recorded_system_prompt(transcript: Path) -> None:
    assert run("instructions", transcript).stdout == "Always rule\n"


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        (said("user", {"type": "text", "text": "Go on"}), "USER Go on"),
        (
            said("user", {"type": "text", "text": "<command-name>/x:y</command-name>"}),
            "USER TYPED /x:y",
        ),
        (
            {
                "type": "attachment",
                "attachment": {
                    "type": "queued_command",
                    "commandMode": "prompt",
                    "prompt": [{"type": "text", "text": "Add tests too"}],
                },
            },
            "USER Add tests too",
        ),
        (
            said("assistant", call("Skill", skill="x:y"), parent_tool_use_id="a"),
            "subagent OPENED x:y",
        ),
        (said("user", {"type": "text", "text": "Hidden"}, isMeta=True), None),
        (said("user", {"type": "text", "text": "Sum"}, isCompactSummary=True), None),
        (said("user", {"type": "text", "text": "<task-notification>x"}), None),
        (
            said(
                "assistant",
                call("Read", file_path="C:\\p\\skills\\testing\\SKILL.md"),
            ),
            "NAMED IN Read",
        ),
    ],
)
def test_show_prints_what_the_user_said_and_the_agent_read(
    tmp_path: Path, record: dict[str, Any], expected: str | None
) -> None:
    path = tmp_path / "session.jsonl"
    path.write_text(json.dumps(record) + "\n" + json.dumps(said("assistant")), "utf-8")

    lines = run("show", path).stdout.splitlines()

    assert lines[0] == "no skill listing is recorded here"
    assert len(lines) == (1 if expected is None else 2)
    assert expected is None or expected in lines[1]


def test_show_names_each_subagent_transcript(transcript: Path) -> None:
    agent = transcript.with_suffix("") / "subagents" / "agent-1.jsonl"
    agent.parent.mkdir(parents=True)
    agent.touch()

    assert f"subagent transcript: {agent}" in run("show", transcript).stdout


@pytest.mark.parametrize("root", ["/old/repo", "/old/repo/"])
def test_cut_moves_only_the_named_folder(
    transcript: Path, tmp_path: Path, root: str
) -> None:
    copy = tmp_path / "copy.jsonl"
    clone = tmp_path / "clone"

    cut = run("cut", transcript, 5, copy, "--move", root, clone)

    assert cut.returncode == 0
    kept = [json.loads(line) for line in copy.read_text("utf-8").splitlines()]
    assert [record["type"] for record in kept] == ["user", "user", "attachment"]
    assert kept[0]["cwd"] == str(clone.resolve())
    text = kept[1]["message"]["content"][0]["text"]
    assert text == (
        f"in\n{clone.resolve()}/src, not /old/repo-docs or /private/old/repo"
    )
    assert len({record["sessionId"] for record in kept}) == 1


@pytest.mark.parametrize(
    ("line", "moves", "message"),
    [
        (5, [], "add a --move for /old/repo"),
        (5, ["--move", "/other", "/clone"], "is under /other"),
        (1, [], "no conversation"),
    ],
)
def test_cut_refuses_a_copy_that_cannot_be_replayed(
    transcript: Path, tmp_path: Path, line: int, moves: list[str], message: str
) -> None:
    refused = run("cut", transcript, line, tmp_path / "copy.jsonl", *moves)

    assert refused.returncode == 1
    assert message in refused.stderr


@pytest.mark.parametrize("text", ["", "not JSON", '{"type": "session_meta"}'])
def test_show_refuses_what_is_not_a_claude_code_session(
    tmp_path: Path, text: str
) -> None:
    path = tmp_path / "other.jsonl"
    path.write_text(text, encoding="utf-8")

    refused = run("show", path)

    assert refused.returncode == 1
    assert refused.stderr.startswith("session: ")


def test_reader_refuses_records_it_cannot_read(tmp_path: Path) -> None:
    path = tmp_path / "session.jsonl"
    listing = {"type": "skill_listing", "content": "a new format"}
    records = [{"type": "attachment", "attachment": listing}, said("assistant")]
    path.write_text("\n".join(map(json.dumps, records)), encoding="utf-8")

    assert "skill listing in a new format" in run("show", path).stderr
    assert "no system prompt is recorded" in run("instructions", path).stderr
