"""Select contributor plugins from the tommystandards marketplace's plugin list."""

import json
import re
from collections.abc import Iterable, MutableMapping
from dataclasses import dataclass
from importlib.resources import files
from pathlib import PurePosixPath
from typing import Any

import tomlkit
import yaml

from repo_standards.errors import RepoStandardsError
from repo_standards.plugins import (
    MARKETPLACE_REPOSITORY,
    ORGANIZATION,
    Catalog,
    published_catalog,
    repository_url,
)

CLAUDE = ".claude/settings.json"
CODEX = ".codex/config.toml"
# Before the central marketplace, each publisher was its own `tjentic-<publisher>`
# marketplace. Applying removes them and the plugins installed from them.
RETIRED_MARKETPLACE_PREFIX = "tjentic-"
# The marketplace's name before it was renamed. Applying moves what is declared under it.
FORMER_MARKETPLACE_NAME = "tjentic"
GITHUB_PREFIX = re.compile(
    r"^(?:https://github\.com/|ssh://git@github\.com/|git@github\.com:)", re.IGNORECASE
)
# The marketplace's addresses before it moved to tommystandards. Applying replaces them.
MOVED_SOURCES = frozenset(
    {
        f"tjentic/{MARKETPLACE_REPOSITORY}",
        f"https://github.com/tjentic/{MARKETPLACE_REPOSITORY}.git",
    }
)


@dataclass(frozen=True, slots=True)
class Host:
    """What one client's settings file calls things, and how it declares us."""

    marketplaces: str
    plugins: str
    declaration: dict[str, Any]


HOSTS = {
    CLAUDE: Host(
        "extraKnownMarketplaces",
        "enabledPlugins",
        {
            "source": {
                "source": "github",
                "repo": f"{ORGANIZATION}/{MARKETPLACE_REPOSITORY}",
            }
        },
    ),
    CODEX: Host(
        "marketplaces",
        "plugins",
        {"source_type": "git", "source": repository_url(MARKETPLACE_REPOSITORY)},
    ),
}


class SelectionError(RepoStandardsError):
    """The requested plugins or the project's settings cannot be reconciled."""


def table(value: Any, name: str) -> MutableMapping[str, Any]:
    if not isinstance(value, MutableMapping):
        raise TypeError(f"{name} must be a table")
    return value


def matches_files(paths: list[PurePosixPath], patterns: Iterable[str]) -> bool:
    for pattern in patterns:
        if any(path.match(pattern, case_sensitive=True) for path in paths):
            return True
    return False


def with_dependencies(catalog: Catalog, names: Iterable[str]) -> list[str]:
    """Name each plugin once, with every plugin it needs, because Codex installs none."""
    found: set[str] = set()
    pending = list(names)
    while pending:
        name = pending.pop()
        if name not in found:
            found.add(name)
            pending.extend(catalog.plugins[name].dependencies)
    return sorted(found)


def required_entries(
    paths: Iterable[str], catalog: Catalog | None, selected: Iterable[str]
) -> dict[str, dict[str, Any]]:
    """Settings each host needs: the plugins the files detect or the caller names.

    `catalog` is the plugin list; it defaults to the marketplace's published one.
    """
    catalog = published_catalog() if catalog is None else catalog
    wanted = set(selected)
    if missing := wanted.difference(catalog.plugins):
        raise SelectionError(
            f"Unknown plugins: {', '.join(sorted(missing))}. "
            f"Choose from: {', '.join(sorted(catalog.plugins))}"
        )
    names = [PurePosixPath(path) for path in paths]
    detected = [
        name
        for name, plugin in catalog.plugins.items()
        if name in wanted or matches_files(names, plugin.match)
    ]
    if not detected:
        return {}
    plugins = [
        f"{name}@{catalog.name}" for name in with_dependencies(catalog, detected)
    ]
    claude: dict[str, Any] = {
        "extraKnownMarketplaces": {catalog.name: HOSTS[CLAUDE].declaration},
        "enabledPlugins": dict.fromkeys(plugins, True),
    }
    codex: dict[str, Any] = {
        "marketplaces": {catalog.name: HOSTS[CODEX].declaration},
        "plugins": {plugin: {"enabled": True} for plugin in plugins},
    }
    return {CLAUDE: claude, CODEX: codex}


def is_retired(name: str) -> bool:
    """Whether a marketplace name, or a `plugin@marketplace` key, is a retired one."""
    return name.rpartition("@")[2].startswith(RETIRED_MARKETPLACE_PREFIX)


def retire(
    settings: MutableMapping[str, Any], marketplaces: str, plugins: str
) -> list[str]:
    """Remove the retired per-publisher marketplaces and their plugins.

    `marketplaces` and `plugins` name the host's two sections. Anything else in
    them, including another team's marketplace, stays.
    """
    removed = []
    for section in (marketplaces, plugins):
        entries = settings.get(section)
        if isinstance(entries, MutableMapping):
            for name in [name for name in entries if is_retired(name)]:
                del entries[name]
                removed.append(f"{section}.{name}")
    return removed


def address_of(source: object) -> str | None:
    """The GitHub `owner/name` a declaration's source names, in any address form."""
    if isinstance(source, MutableMapping):
        source = source.get("repo") or source.get("url")
    if not isinstance(source, str):
        return None
    address = GITHUB_PREFIX.sub("", source).casefold()
    return address.removesuffix("/").removesuffix(".git")


def readdress(declaration: MutableMapping[str, Any], current: dict[str, Any]) -> None:
    """Point a moved declaration at the current address, keeping its other settings."""
    for key, value in current.items():
        old = declaration.get(key)
        if isinstance(value, dict) and isinstance(old, MutableMapping):
            kept = {k: v for k, v in old.items() if k not in {"repo", "url"}}
            declaration[key] = {**kept, **value}
        else:
            declaration[key] = value


def rename(settings: MutableMapping[str, Any], host: Host, name: str) -> list[str]:
    """Move the marketplace and its plugins from its former name to its current one.

    Nothing moves when either name is declared for another source, so another
    marketplace and its plugins stay, and `merge` reports a conflict.
    """
    if name == FORMER_MARKETPLACE_NAME:
        return []
    changes = []
    declared = settings.get(host.marketplaces)
    if isinstance(declared, MutableMapping):
        ours = {
            f"{owner}/{MARKETPLACE_REPOSITORY}"
            for owner in (FORMER_MARKETPLACE_NAME, ORGANIZATION)
        }
        for key in (name, FORMER_MARKETPLACE_NAME):
            if key not in declared:
                continue
            entry = table(declared[key], f"{host.marketplaces}.{key}")
            if address_of(entry.get("source")) not in ours:
                return []
        if FORMER_MARKETPLACE_NAME in declared:
            former = declared.pop(FORMER_MARKETPLACE_NAME)
            if name not in declared:
                readdress(former, host.declaration)
                declared[name] = former
            changes.append(f"{host.marketplaces}.{FORMER_MARKETPLACE_NAME}")
    enabled = settings.get(host.plugins)
    if isinstance(enabled, MutableMapping):
        for key in [k for k in enabled if k.endswith(f"@{FORMER_MARKETPLACE_NAME}")]:
            value = enabled.pop(key)
            enabled.setdefault(f"{key.rpartition('@')[0]}@{name}", value)
            changes.append(f"{host.plugins}.{key}")
    return changes


def merge(
    settings: MutableMapping[str, Any],
    required: dict[str, Any],
    prefix: tuple[str, ...] = (),
) -> list[str]:
    changes = []
    for key, expected in required.items():
        path = (*prefix, key)
        if key not in settings:
            settings[key] = expected
            changes.append(".".join(path))
        elif isinstance(expected, dict):
            changes.extend(merge(table(settings[key], ".".join(path)), expected, path))
        elif expected is True and path[0] in {"enabledPlugins", "plugins"}:
            if settings[key] is not True:
                settings[key] = True
                changes.append(".".join(path))
        elif settings[key] in MOVED_SOURCES and key in {"repo", "source"}:
            settings[key] = expected
            changes.append(".".join(path))
        elif settings[key] != expected:
            raise SelectionError(
                f"Conflicting marketplace setting at {'.'.join(path)}: "
                f"expected {json.dumps(expected)}"
            )
    return changes


def settings_updates(
    paths: Iterable[str],
    existing: dict[str, str],
    *,
    catalog: Catalog | None = None,
    selected: Iterable[str] = (),
) -> dict[str, str]:
    """Render only the files that need changes; generators can pass planned paths."""
    catalog = published_catalog() if catalog is None else catalog
    entries = required_entries(paths, catalog, selected)
    return render_updates(entries, existing, catalog.name)


def render_updates(
    entries: dict[str, dict[str, Any]], existing: dict[str, str], name: str
) -> dict[str, str]:
    """Move each settings file to the marketplace `name`, then add what it lacks.

    A file that names the former marketplace is moved even when nothing is selected.
    Retired entries are replaced only where something is selected.
    """
    updates = {}
    for path, host in HOSTS.items():
        required = entries.get(path, {})
        current = existing.get(path)
        if not required and FORMER_MARKETPLACE_NAME not in (current or ""):
            continue
        try:
            if path == CLAUDE:
                data = table(json.loads(current) if current is not None else {}, path)
            else:
                data = tomlkit.parse(current or "")
        except ValueError as error:
            raise SelectionError(f"{path}: {error}") from error
        changed = retire(data, host.marketplaces, host.plugins) if required else []
        changed += rename(data, host, name)
        if merge(data, required) or changed:
            if path == CLAUDE:
                updates[path] = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
            else:
                # Removing the first table leaves its blank separator line behind.
                updates[path] = tomlkit.dumps(data).lstrip("\n")
    return updates


WORKFLOW = ".github/workflows/repository-standards.yml"


# The caller `workflow_text` wrote before the move, under the old organization.
MOVED_CALLER = re.compile(
    r"uses: tjentic/plugin-template/\.github/workflows/repository-standards\.yml@[0-9a-f]{40}"
)
CALLER = re.compile(
    r"uses: tommystandards/plugin-template/\.github/workflows/repository-standards\.yml@[0-9a-f]{40}"
)


def is_moved_caller(existing: str, desired: str) -> bool:
    """Whether `existing` is `desired` as generated before the move to tommystandards."""
    uses = CALLER.search(desired)
    return (
        uses is not None
        and MOVED_CALLER.search(existing) is not None
        and MOVED_CALLER.sub(uses.group(0), existing) == desired
    )


def is_repinned_caller(existing: str, desired: str) -> bool:
    """Whether `existing` is `desired` but for the commit it calls.

    Renovate moves that pin. A commit hash doesn't say which of two is newer, so the
    caller keeps the one it has.
    """
    return CALLER.sub("", existing) == CALLER.sub("", desired)


def workflow_text(selected: Iterable[str] = ()) -> str:
    """Build a reusable-workflow caller that makes CI select what local setup did.

    PyYAML writes it because `check` compares this text byte for byte with the file a
    repository already holds, and a second writer would change what every repository holds.
    """
    source = files(__package__).joinpath("workflow.yml").read_text(encoding="utf-8")
    choices = list(selected)
    if not choices:
        return source
    if any("${{" in choice for choice in choices):
        raise SelectionError("Workflow inputs must be literal plugin names")
    workflow = yaml.safe_load(source)
    workflow["jobs"]["standards"]["with"] = {"select": "\n".join(choices)}
    return yaml.safe_dump(workflow, sort_keys=False)


def starter_files(
    paths: Iterable[str],
    *,
    catalog: Catalog | None = None,
    selected: Iterable[str] = (),
) -> dict[str, str]:
    """Use the same policy for the new repository and its future CI runs."""
    choices = tuple(selected)
    rendered = settings_updates(paths, {}, catalog=catalog, selected=choices)
    rendered[WORKFLOW] = workflow_text(choices)
    return rendered
