"""Bring a standards publisher to the template's shape, and find where one differs.

Every publisher shares this shape: a `skills.yml` workflow that runs this
template's action at a pinned commit, Renovate's tommystandards preset, `AGENTS.md`
with a `CLAUDE.md` that only imports it, and client settings that select
`template` and `python`.
"""

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Any

import yaml
from marketplace.catalog import Catalog
from marketplace.errors import MarketplaceError
from tomlkit.exceptions import TOMLKitError

from repo_standards.errors import RepoStandardsError
from repo_standards.plugins import published_catalog
from repo_standards.updates import planned_updates, setup_lock, write

WORKFLOW = ".github/workflows/skills.yml"
RENOVATE = "renovate.json"
RENOVATE_PRESET = "github>tommystandards/renovate-config"
AGENTS = "AGENTS.md"
CLAUDE = "CLAUDE.md"

# Renovate reads the first of these it finds, so a second one would hide the other.
_RENOVATE_ELSEWHERE = (
    "renovate.json5",
    ".github/renovate.json",
    ".github/renovate.json5",
    ".gitlab/renovate.json",
    ".gitlab/renovate.json5",
    ".renovaterc",
    ".renovaterc.json",
    ".renovaterc.json5",
)
_RENOVATE_SCHEMA = "https://docs.renovatebot.com/renovate-schema.json"
_IMPORT = "@AGENTS.md"
# The spellings of the import that mean the same file.
_IMPORTS = (_IMPORT, "@./AGENTS.md")
_ACTION = "tommystandards/plugin-template"
_TEMPLATE_REPOSITORY = "plugin-template"
# The template's tasks write a publisher's skills, and every publisher runs
# Python checks such as check_skills.py.
_REQUIRED_PLUGINS = ("template", "python")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_USES = re.compile(r"(?P<lead>uses: )(?P<action>[^@\s]+)@(?P<ref>\S+)")
_PLUGIN_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_PLACEHOLDER = "TEMPLATE_COMMIT"
# Stands in for the template commit of a workflow that pins none.
_NO_COMMIT = "0" * 40


class PublisherError(RepoStandardsError):
    """A publisher's files need a person's judgement before setup can finish."""


@dataclass(frozen=True, slots=True)
class Plan:
    """The shape files that differ, each with its fixed text, and the plugins to select."""

    files: dict[str, str]
    plugins: tuple[str, ...]


def _mapping(value: object) -> dict[str, Any]:
    """A YAML mapping, or an empty one for any other value."""
    return value if isinstance(value, dict) else {}


def _load_yaml(path: Path, text: str) -> object:
    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise PublisherError(f"{path}: invalid YAML: {error}") from error
    else:
        return document


def _uses(document: object) -> Iterator[str]:
    """Every action or reusable workflow a workflow document names."""
    for job in _mapping(_mapping(document).get("jobs")).values():
        if isinstance(uses := _mapping(job).get("uses"), str):
            yield uses
        steps = _mapping(job).get("steps")
        for step in steps if isinstance(steps, list) else []:
            if isinstance(uses := _mapping(step).get("uses"), str):
                yield uses


def _is_template(uses: str) -> bool:
    return uses.casefold().startswith((f"{_ACTION}@", f"{_ACTION}/"))


def _comparable(document: object) -> object:
    """A workflow without what setup carries over: the template step's commit and plugins."""
    if isinstance(document, dict):
        if isinstance(uses := document.get("uses"), str) and _is_template(uses):
            inputs = {
                key: value
                for key, value in _mapping(document.get("with")).items()
                if key != "select"
            }
            return {
                **{key: _comparable(value) for key, value in document.items()},
                "uses": _ACTION,
                "with": inputs,
            }
        return {key: _comparable(value) for key, value in document.items()}
    if isinstance(document, list):
        return [_comparable(item) for item in document]
    return document


def _within(current: object, desired: object) -> bool:
    """Whether every setting in `current` is also in `desired`, with the same value.

    A list is within another when each of its items is within one of the other's.
    """
    if isinstance(current, dict) and isinstance(desired, dict):
        return all(
            key in desired and _within(value, desired[key])
            for key, value in current.items()
        )
    if isinstance(current, list) and isinstance(desired, list):
        return all(any(_within(item, other) for other in desired) for item in current)
    return current == desired


@dataclass(frozen=True, slots=True)
class _Workflow:
    """What a publisher's `skills.yml` carries over: its action pins and plugins."""

    pins: Mapping[str, str]
    plugins: tuple[str, ...]

    @classmethod
    def read(cls, document: object) -> _Workflow:
        pins: dict[str, str] = {}
        plugins: list[str] = []
        for uses in _uses(document):
            action, _, ref = uses.partition("@")
            if _COMMIT.fullmatch(ref):
                pins[action] = ref
        for job in _mapping(_mapping(document).get("jobs")).values():
            steps = _mapping(job).get("steps")
            for step in steps if isinstance(steps, list) else []:
                named = _mapping(step).get("uses")
                if isinstance(named, str) and _is_template(named):
                    choices = _mapping(_mapping(step).get("with")).get("select")
                    plugins.extend(str(choices or "").split())
        return cls(pins, tuple(plugins))

    def text(self, commit: str, plugins: Iterable[str]) -> str:
        """The template's `skills.yml` at `commit`, keeping this file's other pins."""
        template = (
            files(__package__)
            .joinpath("workflow-templates/skills.yml")
            .read_text(encoding="utf-8")
            .replace(_PLACEHOLDER, commit)
        )
        rendered = _USES.sub(
            lambda use: (
                f"{use['lead']}{use['action']}@{self.pins[use['action']]}"
                if use["action"] != _ACTION and use["action"] in self.pins
                else use[0]
            ),
            template,
        )
        choices = [
            name for name in dict.fromkeys(plugins) if name not in _REQUIRED_PLUGINS
        ]
        if bad := [name for name in choices if not _PLUGIN_NAME.fullmatch(name)]:
            raise PublisherError(f"Not plugin names: {', '.join(bad)}")
        if choices:
            rendered += "        with:\n          select: |\n"
            rendered += "".join(f"            {name}\n" for name in choices)
        return rendered


@dataclass(frozen=True, slots=True)
class Publisher:
    """A standards publisher's checkout and its repository's name on GitHub."""

    root: Path
    name: str

    def __post_init__(self) -> None:
        if not self.name:
            raise PublisherError(f"{self.root}: the repository needs a name")

    @classmethod
    def at(cls, root: Path) -> Publisher:
        """The publisher checked out at `root`, named for its origin or its folder."""
        root = root.resolve(strict=True)
        try:
            url = _git(root, "remote", "get-url", "origin")
        except PublisherError:
            return cls(root, root.name)
        return cls(root, url.rstrip("/").removesuffix(".git").rpartition("/")[2])

    @property
    def is_template(self) -> bool:
        """Whether this is the template itself, which runs its action unpinned."""
        return self.name == _TEMPLATE_REPOSITORY

    def plan(self, commit: str | None, plugins: Iterable[str] = ()) -> Plan:
        """Each shape file that differs from the template's, and the plugins to select.

        With `commit`, the workflow runs the template at that commit. Without one,
        as in CI, the workflow's own template commit stands, since Renovate moves
        it. Other actions keep the commits the publisher pins.
        """
        changes = self._instruction_files()
        if (renovate := self._renovate_text()) is not None:
            changes[RENOVATE] = renovate
        choices = list(plugins)
        if not self.is_template:
            workflow, choices = self._workflow_text(commit, choices)
            if workflow is not None:
                changes[WORKFLOW] = workflow
        return Plan(changes, tuple(dict.fromkeys([*choices, *_REQUIRED_PLUGINS])))

    def apply(
        self,
        commit: str,
        plugins: Iterable[str] = (),
        catalog: Catalog | None = None,
    ) -> None:
        """Write each shape file that differs and select the plugins, or change nothing."""
        catalog = published_catalog() if catalog is None else catalog
        with setup_lock(self.root):
            found = self.plan(commit, plugins)
            # Rendering the settings first rejects unknown plugins before any write.
            try:
                settings = planned_updates(
                    self.root, catalog, found.plugins, planned=found.files
                )
            # The settings code reports an unreadable settings file this way.
            except (ValueError, TypeError, TOMLKitError) as error:
                raise PublisherError(str(error)) from error
            changes = {**found.files, **settings}
            for relative in changes:
                self._writable(relative)
            self._write_all(changes)
            for relative in changes:
                print(f"Updated {relative}")

    def _read(self, relative: str) -> str | None:
        path = self.root / relative
        if any(
            part.is_symlink()
            for part in (path, *path.parents)
            if part.is_relative_to(self.root)
        ):
            raise PublisherError(
                f"{path}: expected a file in the repository, not a link: replace it "
                "with the file it points to, such as @AGENTS.md for CLAUDE.md"
            )
        try:
            text = path.read_text(encoding="utf-8-sig")
        except FileNotFoundError:
            return None
        else:
            return text

    def _workflow_text(
        self, commit: str | None, plugins: Sequence[str]
    ) -> tuple[str | None, list[str]]:
        """The fixed `skills.yml`, or None when it matches, and every plugin it selects.

        Setup carries over the file's commits and plugins and refuses to drop any
        other setting the template's workflow doesn't hold.
        """
        path = self.root / WORKFLOW
        for other in sorted(path.parent.glob("*.y*ml")):
            text = other.read_text(encoding="utf-8-sig")
            if other.name != path.name and any(
                map(_is_template, _uses(_load_yaml(other, text)))
            ):
                raise PublisherError(
                    f"{other}: run the template's action only from skills.yml, "
                    "carrying any select input there, and delete a caller of its "
                    "reusable workflow, requiring the `skills` check in the ruleset"
                )
        current = self._read(WORKFLOW)
        document = None if current is None else _load_yaml(path, current)
        if unpinned := [
            use
            for use in _uses(document)
            if not _is_template(use)
            and "@" in use
            and not _COMMIT.fullmatch(use.partition("@")[2])
        ]:
            raise PublisherError(
                f"{path}: pin {', '.join(unpinned)} to a full commit, as Renovate "
                "moves pins, then run setup again"
            )
        found = _Workflow.read(document)
        choices = [*found.plugins, *plugins]
        desired = found.text(commit or found.pins.get(_ACTION, _NO_COMMIT), choices)
        wanted = yaml.safe_load(desired)
        if document is not None and not _within(
            _comparable(document), _comparable(wanted)
        ):
            raise PublisherError(
                f"{path}: move what the template's workflow doesn't hold, such as "
                "other jobs, steps, triggers or job settings, to another workflow, "
                "such as ci.yml, keeping job names that rulesets require"
            )
        # The same settings in other quoting or with comments need no change.
        return (None if document == wanted else desired), choices

    def _renovate_text(self) -> str | None:
        """The fixed `renovate.json`, or None when it already extends the preset."""
        elsewhere = [
            name for name in _RENOVATE_ELSEWHERE if (self.root / name).exists()
        ]
        if self._in_package_json():
            elsewhere.append("the renovate key of package.json")
        if elsewhere:
            raise PublisherError(
                f"{self.root}: move the Renovate settings in {', '.join(elsewhere)} "
                f"into {RENOVATE}, then run setup again"
            )
        current = self._read(RENOVATE)
        if current is None:
            data: dict[str, Any] = {"$schema": _RENOVATE_SCHEMA, "extends": []}
        else:
            try:
                data = json.loads(current)
            except json.JSONDecodeError as error:
                raise PublisherError(
                    f"{self.root / RENOVATE}: invalid JSON: {error}"
                ) from error
            if not isinstance(data, dict) or not isinstance(
                data.setdefault("extends", []), list
            ):
                raise PublisherError(
                    f"{self.root / RENOVATE}: expected an object with an extends list"
                )
        if RENOVATE_PRESET in data["extends"]:
            return None
        data["extends"].insert(0, RENOVATE_PRESET)
        return json.dumps(data, indent=2, ensure_ascii=False) + "\n"

    def _in_package_json(self) -> bool:
        """Whether `package.json` holds Renovate settings, which `renovate.json` hides."""
        text = self._read("package.json")
        try:
            data = None if text is None else json.loads(text)
        except json.JSONDecodeError:
            return False
        return isinstance(data, dict) and "renovate" in data

    def _instruction_files(self) -> dict[str, str]:
        """Make `CLAUDE.md` only import `AGENTS.md`, moving its text there if alone."""
        agents = self._read(AGENTS)
        claude = self._read(CLAUDE)
        changes = {}
        if claude != _IMPORT + "\n":
            own = "\n".join(
                line
                for line in (claude or "").splitlines()
                if line.strip() not in _IMPORTS
            ).strip()
            if own:
                if (agents or "").strip():
                    raise PublisherError(
                        f"{self.root / CLAUDE}: merge its instructions into "
                        f"{AGENTS}, then run setup again"
                    )
                agents = changes[AGENTS] = own + "\n"
            changes[CLAUDE] = _IMPORT + "\n"
        if not (agents or "").strip():
            raise PublisherError(
                f"{self.root / AGENTS}: write the repository's contributor instructions"
            )
        return changes

    def _writable(self, relative: str) -> None:
        """Refuse a destination whose folder is a file, before anything is written."""
        for folder in reversed((self.root / relative).parents):
            if (
                folder.is_relative_to(self.root)
                and folder.exists()
                and not folder.is_dir()
            ):
                raise PublisherError(f"{folder}: expected a folder, found a file")

    def _write_all(self, changes: Mapping[str, str]) -> None:
        """Write every file, or restore each one written so far and re-raise."""
        paths = {relative: self.root / relative for relative in changes}
        originals = {
            relative: path.read_bytes() if path.exists() else None
            for relative, path in paths.items()
        }
        written = []
        try:
            for relative, text in changes.items():
                write(paths[relative], text)
                written.append(relative)
        except OSError:
            for relative in written:
                if (original := originals[relative]) is None:
                    paths[relative].unlink()
                else:
                    paths[relative].write_bytes(original)
            raise


def _git(root: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *args],
            check=True,
            capture_output=True,
            encoding="utf-8",
        )
    except subprocess.CalledProcessError as error:
        raise PublisherError(
            f"git {' '.join(args)} failed in {root}: {error.stderr.strip()}"
        ) from error
    else:
        return result.stdout.strip()


def template_commit(template: Path) -> str:
    """The template checkout's commit, which must be its remote's current `main`."""
    _git(template, "fetch", "--quiet", "origin", "main")
    if _git(template, "status", "--porcelain"):
        raise PublisherError(
            f"{template}: commit or discard local changes, so the pin names a "
            "published commit"
        )
    head = _git(template, "rev-parse", "HEAD")
    main = _git(template, "rev-parse", "FETCH_HEAD")
    if head != main:
        raise PublisherError(
            f"{template}: check out origin/main ({main}), so the publisher pins "
            "the current template"
        )
    return head


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="the publisher repository")
    parser.add_argument(
        "--template", type=Path, required=True, help="this template's checkout"
    )
    parser.add_argument(
        "--select",
        action="append",
        default=[],
        metavar="PLUGIN",
        help="also select a plugin that file detection can't find",
    )
    args = parser.parse_args()
    try:
        commit = template_commit(args.template.resolve(strict=True))
        Publisher.at(args.root).apply(commit, args.select)
    except (
        RepoStandardsError,
        MarketplaceError,
        ValueError,
        OSError,
        subprocess.CalledProcessError,
    ) as error:
        print(error, file=sys.stderr)
        return 1
    return 0
