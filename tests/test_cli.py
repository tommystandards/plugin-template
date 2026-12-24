import json
import subprocess
import tomllib
from pathlib import Path

import pytest
import yaml

from repo_standards.selection import CLAUDE, CODEX, WORKFLOW

LEGACY_CLAUDE = {
    "extraKnownMarketplaces": {
        "tjentic-python": {
            "source": {"source": "github", "repo": "tommystandards/python"}
        },
        "team": {"source": {"source": "github", "repo": "team/plugins"}},
    },
    "enabledPlugins": {"python@tjentic-python": True, "tool@team": True},
}
LEGACY_CODEX = """\
# keep this comment
[marketplaces.tjentic-python]
source_type = "git"
source = "https://github.com/tommystandards/python.git"

[marketplaces.team]
source_type = "git"
source = "https://example.org/plugins.git"

[plugins."python@tjentic-python"]
enabled = true

[plugins."tool@team"]
enabled = true
"""


def command(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["repo-standards", args[0], str(root), *args[1:]],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )


def claude_plugins(root: Path) -> set[str]:
    return set(json.loads((root / CLAUDE).read_text())["enabledPlugins"])


def codex_plugins(root: Path) -> set[str]:
    return set(tomllib.loads((root / CODEX).read_text())["plugins"])


def test_rust_repository_gets_the_rust_plugin(tmp_path: Path) -> None:
    (tmp_path / "Cargo.toml").touch()
    assert command(tmp_path, "check").returncode == 1
    assert command(tmp_path, "apply").returncode == 0
    assert json.loads((tmp_path / CLAUDE).read_text()) == {
        "extraKnownMarketplaces": {
            "tommystandards": {
                "source": {"source": "github", "repo": "tommystandards/marketplace"}
            }
        },
        "enabledPlugins": {"rust@tommystandards": True},
    }
    assert tomllib.loads((tmp_path / CODEX).read_text()) == {
        "marketplaces": {
            "tommystandards": {
                "source_type": "git",
                "source": "https://github.com/tommystandards/marketplace.git",
            }
        },
        "plugins": {"rust@tommystandards": {"enabled": True}},
    }
    assert command(tmp_path, "check").returncode == 0


def test_selecting_diesel_also_enables_rust_for_codex(tmp_path: Path) -> None:
    assert command(tmp_path, "apply", "--select", "diesel").returncode == 0
    assert codex_plugins(tmp_path) == {"diesel@tommystandards", "rust@tommystandards"}
    assert claude_plugins(tmp_path) == {"diesel@tommystandards", "rust@tommystandards"}


def test_apply_replaces_old_per_publisher_entries(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").touch()
    (tmp_path / CLAUDE).parent.mkdir()
    (tmp_path / CLAUDE).write_text(json.dumps(LEGACY_CLAUDE), encoding="utf-8")
    (tmp_path / CODEX).parent.mkdir()
    (tmp_path / CODEX).write_text(LEGACY_CODEX, encoding="utf-8")
    stale = command(tmp_path, "check")
    assert stale.returncode == 1 and "Conflicting" not in stale.stderr
    applied = command(tmp_path, "apply")
    assert applied.returncode == 0, applied.stderr
    assert claude_plugins(tmp_path) == {"python@tommystandards", "tool@team"}
    assert codex_plugins(tmp_path) == {"python@tommystandards", "tool@team"}
    claude = json.loads((tmp_path / CLAUDE).read_text())
    assert set(claude["extraKnownMarketplaces"]) == {"tommystandards", "team"}
    codex = tomllib.loads((tmp_path / CODEX).read_text())
    assert set(codex["marketplaces"]) == {"tommystandards", "team"}
    assert "# keep this comment" in (tmp_path / CODEX).read_text()
    assert command(tmp_path, "check").returncode == 0


def test_unknown_plugin_name_fails_clearly(tmp_path: Path) -> None:
    failed = command(tmp_path, "apply", "--select", "ruts")
    assert failed.returncode == 1
    assert "Unknown plugins: ruts" in failed.stderr
    assert "rust" in failed.stderr
    assert not (tmp_path / CLAUDE).exists()


def test_catalog_option_is_gone(tmp_path: Path) -> None:
    assert command(tmp_path, "apply", "--catalog", "team.toml").returncode == 2


def test_second_stack_preserves_project_settings(tmp_path: Path) -> None:
    codex = tmp_path / CODEX
    codex.parent.mkdir()
    codex.write_text(
        '# keep this comment\n[plugins."other@team"]\nenabled = false\n',
        encoding="utf-8",
    )
    first = command(tmp_path, "apply", "--select", "rust")
    assert first.returncode == 0, first.stderr
    (tmp_path / "Cargo.toml").touch()
    (tmp_path / "hooks").mkdir()
    (tmp_path / "hooks/update.py").touch()
    assert command(tmp_path, "check").returncode == 1
    assert command(tmp_path, "apply").returncode == 0
    before = [p.read_bytes() for p in (codex, tmp_path / CLAUDE)]
    assert "keep this comment" in codex.read_text()
    assert tomllib.loads(codex.read_text())["plugins"] == {
        "other@team": {"enabled": False},
        "python@tommystandards": {"enabled": True},
        "rust@tommystandards": {"enabled": True},
    }
    assert command(tmp_path, "apply").returncode == 0
    assert before == [p.read_bytes() for p in (codex, tmp_path / CLAUDE)]


def test_apply_moves_settings_that_select_nothing(tmp_path: Path) -> None:
    codex = tmp_path / CODEX
    codex.parent.mkdir()
    codex.write_text('[plugins."python@tjentic"]\nenabled = true\n', encoding="utf-8")
    claude = tmp_path / CLAUDE
    claude.parent.mkdir()
    claude.write_text("", encoding="utf-8")
    assert command(tmp_path, "check").returncode == 1
    assert command(tmp_path, "apply").returncode == 0
    assert codex_plugins(tmp_path) == {"python@tommystandards"}
    assert claude.read_text() == ""
    assert command(tmp_path, "check").returncode == 0


@pytest.mark.parametrize(
    "existing", ["[broken", '[marketplaces.tommystandards]\nsource_type="local"\n']
)
def test_both_configs_validated_before_write(tmp_path: Path, existing: str) -> None:
    codex = tmp_path / CODEX
    codex.parent.mkdir()
    codex.write_text(existing, encoding="utf-8")
    (tmp_path / "Cargo.toml").touch()
    failed = command(tmp_path, "apply")
    assert failed.returncode != 0
    assert codex.read_text() == existing
    assert not (tmp_path / CLAUDE).exists()


def test_workflow_carries_the_selection_into_ci(tmp_path: Path) -> None:
    args = ["--select", "learning", "--workflow"]
    assert command(tmp_path, "apply", *args).returncode == 0
    job = yaml.safe_load((tmp_path / WORKFLOW).read_text())["jobs"]["standards"]
    assert job["with"] == {"select": "learning"}
    assert command(tmp_path, "check", *args).returncode == 0
    (tmp_path / WORKFLOW).write_text("custom workflow\n", encoding="utf-8")
    assert command(tmp_path, "apply", *args).returncode != 0
    assert (tmp_path / WORKFLOW).read_text() == "custom workflow\n"


def test_a_caller_generated_before_the_move_is_replaced(tmp_path: Path) -> None:
    args = ["--select", "learning", "--workflow"]
    assert command(tmp_path, "apply", *args).returncode == 0
    current = (tmp_path / WORKFLOW).read_text(encoding="utf-8")
    old = current.replace("uses: tommystandards/", "uses: tjentic/").replace(
        current.split("@")[1][:40], "a" * 40
    )
    (tmp_path / WORKFLOW).write_text(old, encoding="utf-8")
    assert command(tmp_path, "check", *args).returncode == 1
    assert command(tmp_path, "apply", *args).returncode == 0
    assert (tmp_path / WORKFLOW).read_text(encoding="utf-8") == current


def pinned_at(workflow: str, commit: str) -> str:
    return workflow.replace(workflow.split("@")[1][:40], commit)


@pytest.mark.parametrize(
    "commit",
    ["e66988d419112eba6a657a8f7434f9cbddcb0dbe", "a" * 40],
    ids=["previous", "other"],
)
def test_a_caller_at_another_commit_is_left_to_renovate(
    tmp_path: Path, commit: str
) -> None:
    args = ["--select", "learning", "--workflow"]
    assert command(tmp_path, "apply", *args).returncode == 0
    repinned = pinned_at((tmp_path / WORKFLOW).read_text(encoding="utf-8"), commit)
    (tmp_path / WORKFLOW).write_text(repinned, encoding="utf-8")
    assert command(tmp_path, "check", *args).returncode == 0
    (tmp_path / CLAUDE).unlink()
    assert command(tmp_path, "apply", *args).returncode == 0
    assert claude_plugins(tmp_path) == {"learning@tommystandards"}
    assert (tmp_path / WORKFLOW).read_text(encoding="utf-8") == repinned


@pytest.mark.parametrize(
    ("generated", "edited"),
    [
        ("learning", "documentation"),
        ("jobs:", "env: {}\njobs:"),
        ("repository-standards.yml@", "repository-standards.yml@main # "),
        ("tommystandards/plugin-template", "someone/plugin-template"),
    ],
    ids=["inputs", "added-key", "branch", "fork"],
)
def test_an_edited_caller_is_refused(
    tmp_path: Path, generated: str, edited: str
) -> None:
    args = ["--select", "learning", "--workflow"]
    assert command(tmp_path, "apply", *args).returncode == 0
    workflow = (tmp_path / WORKFLOW).read_text(encoding="utf-8")
    changed = pinned_at(workflow, "a" * 40).replace(generated, edited)
    (tmp_path / WORKFLOW).write_text(changed, encoding="utf-8")
    for mode in ("check", "apply"):
        result = command(tmp_path, mode, *args)
        assert result.returncode == 1
        assert "differs" in result.stderr
    assert (tmp_path / WORKFLOW).read_text(encoding="utf-8") == changed


def test_workflow_without_a_selection_passes_no_inputs(tmp_path: Path) -> None:
    assert (
        command(tmp_path, "apply", "--select", "learning", "--workflow").returncode == 0
    )
    (tmp_path / "Cargo.toml").touch()
    (tmp_path / WORKFLOW).unlink()
    assert command(tmp_path, "apply", "--workflow").returncode == 0
    job = yaml.safe_load((tmp_path / WORKFLOW).read_text())["jobs"]["standards"]
    assert "with" not in job


def test_frameworks_need_explicit_selection(tmp_path: Path) -> None:
    (tmp_path / "Cargo.toml").write_text(
        '[dependencies]\ndiesel = "2"\n', encoding="utf-8"
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src/main.rs").write_text("use diesel::prelude::*;\n", encoding="utf-8")
    assert command(tmp_path, "apply").returncode == 0
    assert claude_plugins(tmp_path) == {"rust@tommystandards"}
    args = ["--select", "diesel"]
    assert command(tmp_path, "check", *args).returncode == 1
    assert command(tmp_path, "apply", *args).returncode == 0
    assert codex_plugins(tmp_path) == {"rust@tommystandards", "diesel@tommystandards"}
    assert command(tmp_path, "check", *args).returncode == 0


@pytest.mark.parametrize("plugin", ["learning", "documentation"])
def test_plugin_needs_explicit_selection(tmp_path: Path, plugin: str) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "[project]\nname = 'x'\n", encoding="utf-8"
    )
    (tmp_path / "README.md").write_text("# x\n", encoding="utf-8")
    assert command(tmp_path, "apply").returncode == 0
    assert claude_plugins(tmp_path) == {"python@tommystandards"}
    args = ["--select", plugin]
    assert command(tmp_path, "check", *args).returncode == 1
    assert command(tmp_path, "apply", *args).returncode == 0
    assert claude_plugins(tmp_path) == {
        "python@tommystandards",
        f"{plugin}@tommystandards",
    }
    assert codex_plugins(tmp_path) == {
        "python@tommystandards",
        f"{plugin}@tommystandards",
    }
    assert command(tmp_path, "check", *args).returncode == 0
