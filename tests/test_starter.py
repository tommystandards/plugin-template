"""The starter a new skill begins from, against TJentic's own check."""

import os
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest

STARTER = (
    Path(__file__).parents[1]
    / "plugins/template/skills/tasks/new-skill/assets/starter.md"
)
TJ = os.environ.get("TJ")


@pytest.mark.skipif(TJ is None, reason="TJ names no tj to check with")
def test_starter_is_refused_until_it_says_when_it_loads(
    tmp_path: Path, make_plugin: Callable[..., Path]
) -> None:
    plugin = make_plugin(tmp_path, "sample", ["conventions/tides"])
    skill = plugin / "skills/conventions/tides/SKILL.md"

    def check(text: str) -> tuple[int, str]:
        skill.write_text(text, encoding="utf-8")
        run = subprocess.run(
            [str(TJ), "skills", "check", str(tmp_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        return run.returncode, run.stdout + run.stderr

    starter = STARTER.read_text(encoding="utf-8")
    refused, said = check(starter)
    assert refused == 1 and "conventions/tides/SKILL.md" in said

    filled = {
        "name:": "name: tides",
        "description: Use when": "description: Use when writing a tide table.",
        "  covers-files: []": '  covers-files: ["tides/*.csv"]',
        "  loads-on: {}": "  loads-on: {write: tides/a.csv}",
        "  not-on: {}": "  not-on: {write: prices.csv}",
    }
    lines = [filled.get(line, line) for line in starter.splitlines()]
    kept = [line for line in lines if not line.endswith((": []", ": {}"))]
    failed, said = check("\n".join(kept) + "\n")
    assert not failed, said
