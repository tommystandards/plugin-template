"""Read the one list of tommystandards plugins from the marketplace repository."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from marketplace.catalog import FILE, Catalog, repository_url

from repo_standards.errors import RepoStandardsError

MARKETPLACE_REPOSITORY = "marketplace"
CLONE_TIMEOUT_SECONDS = 60


class PluginListError(RepoStandardsError):
    """The marketplace repository could not be fetched."""


def published_catalog() -> Catalog:
    """Parse the plugin list at the head of the marketplace repository.

    Claude Code and Codex read the marketplace's default branch, so its list is the
    one they see. The pinned `marketplace` package supplies only the parser.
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
        return Catalog.read(Path(scratch) / FILE)
