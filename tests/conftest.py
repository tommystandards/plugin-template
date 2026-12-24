import json
import subprocess
from collections.abc import Callable, Iterable
from pathlib import Path

import pytest

from repo_standards.cli import update
from repo_standards.plugins import Catalog

MARKETPLACE_URL = "https://github.com/tommystandards/marketplace.git"

PLUGINS = """\
name = "tommystandards"
display-name = "tommystandards"
owner = "tommystandards"
description = "A small stand-in for the tommystandards marketplace's list."

[plugins.documentation]
repository = "documentation"

[plugins.learning]
repository = "learning"

[plugins.python]
repository = "python"
match = ["pyproject.toml", "*.py", "*.pyi"]

[plugins.rust]
repository = "rust"
match = ["Cargo.toml", "*.rs"]

[plugins.diesel]
repository = "rust"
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
def publish(published_marketplace: Path) -> Callable[[str | bytes | None], None]:
    """Replace the stand-in marketplace's list, or remove it with `None`."""

    def commit(listing: str | bytes | None) -> None:
        path = published_marketplace / "plugins.toml"
        if listing is None:
            path.unlink()
        elif isinstance(listing, bytes):
            path.write_bytes(listing)
        else:
            path.write_text(listing, encoding="utf-8")
        git(published_marketplace, "commit", "-q", "-am", "Change the list")

    return commit


@pytest.fixture
def catalog(published_marketplace: Path) -> Catalog:
    return Catalog.read(published_marketplace / "plugins.toml")


def skill_text(name: str, body: str = "Use it.", extra: str = "") -> str:
    return f"---\nname: {name}\ndescription: Use when writing {name}.\n{extra}---\n\n{body}\n"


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


@pytest.fixture
def select_template() -> Callable[..., None]:
    """Select the template, and any other plugins, in a repository's settings."""

    def select(root: Path, *plugins: str) -> None:
        update(root, None, ["template", *plugins], apply=True)

    return select
