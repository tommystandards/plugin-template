"""Read the one list of tommystandards plugins from the marketplace repository."""

import subprocess
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    model_validator,
)

from repo_standards.errors import RepoStandardsError

ORGANIZATION = "tommystandards"
MARKETPLACE_REPOSITORY = "marketplace"
LIST_FILE = "plugins.toml"
CLONE_TIMEOUT_SECONDS = 60


class PluginListError(RepoStandardsError):
    """The marketplace's plugin list cannot be fetched or read."""


def repository_url(repository: str) -> str:
    return f"https://github.com/{ORGANIZATION}/{repository}.git"


class Plugin(BaseModel):
    """What this package uses of one listed plugin.

    Other fields are ignored, so the marketplace can add one without failing every
    publisher's check. `marketplace check` is what validates the whole list.
    """

    model_config = ConfigDict(frozen=True)

    repository: str
    path: str = ""
    dependencies: tuple[str, ...] = ()
    match: tuple[Annotated[str, Field(min_length=1)], ...] = ()


class Catalog(BaseModel):
    """What this package uses of the plugin list, ignoring other fields."""

    model_config = ConfigDict(frozen=True)

    name: str
    plugins: dict[str, Plugin]

    @model_validator(mode="after")
    def _listed_dependencies(self) -> Self:
        """Every dependency is looked up in the list when a plugin is selected."""
        for name, plugin in self.plugins.items():
            if unknown := set(plugin.dependencies).difference(self.plugins):
                missing = ", ".join(sorted(unknown))
                raise ValueError(f"{name} depends on unknown {missing}")
        return self

    @classmethod
    def read(cls, path: Path) -> Self:
        try:
            return cls.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))
        except (
            OSError,
            UnicodeDecodeError,
            tomllib.TOMLDecodeError,
            ValidationError,
        ) as error:
            raise PluginListError(f"{path}: {error}") from error


def published_catalog() -> Catalog:
    """Parse the plugin list at the head of the marketplace repository.

    Claude Code and Codex read the marketplace's default branch, so its list is the
    one they see.
    """
    url = repository_url(MARKETPLACE_REPOSITORY)
    with TemporaryDirectory() as scratch:
        try:
            subprocess.run(
                ["git", "clone", "--quiet", "--depth", "1", url, scratch],
                check=True,
                capture_output=True,
                text=True,
                timeout=CLONE_TIMEOUT_SECONDS,
            )
        except subprocess.CalledProcessError as error:
            raise PluginListError(
                f"Cannot fetch {url}: {error.stderr.strip()}"
            ) from error
        except subprocess.TimeoutExpired as error:
            raise PluginListError(f"Fetching {url} timed out") from error
        return Catalog.read(Path(scratch) / LIST_FILE)
