import json
import subprocess
from collections.abc import Callable, Iterable
from pathlib import Path

import pytest
from marketplace.catalog import Catalog

from repo_standards.cli import update, write
from repo_standards.publisher import Publisher

MARKETPLACE_URL = "https://github.com/tjentic/marketplace.git"

PLUGINS = """\
name = "tjentic"
display-name = "TJentic"
owner = "TJentic"
description = "A small stand-in for the tjentic marketplace's list."

[plugins.documentation]
repository = "documentation-standards"

[plugins.learning]
repository = "learning-standards"

[plugins.python]
repository = "python-standards"
match = ["pyproject.toml", "*.py", "*.pyi"]

[plugins.rust]
repository = "rust-standards"
match = ["Cargo.toml", "*.rs"]

[plugins.diesel]
repository = "rust-standards"
path = "plugins/diesel"
dependencies = ["rust"]

[plugins.template]
repository = "plugin-template"
"""


def git(root: Path, *args: str) -> None:
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.org",
            "-C",
            str(root),
            *args,
        ],
        check=True,
        capture_output=True,
    )


@pytest.fixture(autouse=True)
def published_marketplace(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """Serve a local repository wherever the code clones the marketplace.

    Git rewrites the marketplace's GitHub URL to this folder for every process the
    test starts, so no test reaches the network.
    """
    remote = tmp_path_factory.mktemp("marketplace")
    git(remote, "init", "-q")
    (remote / "plugins.toml").write_text(PLUGINS, encoding="utf-8")
    git(remote, "add", "plugins.toml")
    git(remote, "commit", "-q", "-m", "List the plugins")
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", f"url.{remote.as_uri()}.insteadOf")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", MARKETPLACE_URL)
    return remote


@pytest.fixture
def catalog(published_marketplace: Path) -> Catalog:
    return Catalog.read(published_marketplace / "plugins.toml")


def skill_text(name: str, body: str = "Use it.", extra: str = "") -> str:
    return f"---\nname: {name}\ndescription: Use for {name}.\n{extra}---\n\n{body}\n"


@pytest.fixture
def make_plugin() -> Callable[..., Path]:
    """Write `plugins/<name>/` in a repository whose manifests list `listed`.

    `skills` holds `kind/name` paths below the plugin's `skills/`, such as
    `conventions/testing`. It returns the plugin's folder.
    """

    def write(
        repository: Path,
        name: str,
        skills: Iterable[str],
        listed: Iterable[str] = ("./skills/conventions/", "./skills/tasks/"),
    ) -> Path:
        plugin = repository / "plugins" / name
        for manifest in (".claude-plugin", ".codex-plugin"):
            (plugin / manifest).mkdir(parents=True, exist_ok=True)
            (plugin / manifest / "plugin.json").write_text(
                json.dumps({"name": name, "skills": list(listed)}),
                encoding="utf-8",
            )
        for skill in skills:
            path = plugin / "skills" / skill
            path.mkdir(parents=True, exist_ok=True)
            (path / "SKILL.md").write_text(skill_text(path.name), encoding="utf-8")
        return plugin

    return write


COMMIT = "a" * 40


def write_shape(root: Path) -> None:
    """Write the template's shape except the client settings."""
    (root / "AGENTS.md").write_text("# Working here\n", encoding="utf-8")
    for relative, text in (
        Publisher(root, "sample-standards").plan(COMMIT).files.items()
    ):
        write(root / relative, text)


@pytest.fixture
def publisher_files() -> Callable[[Path], None]:
    return write_shape


@pytest.fixture
def select_template() -> Callable[..., None]:
    """Give a repository the template's shape, selecting any other plugins too."""

    def select(root: Path, *plugins: str) -> None:
        write_shape(root)
        update(root, None, [*plugins, "template", "python"], apply=True)

    return select
