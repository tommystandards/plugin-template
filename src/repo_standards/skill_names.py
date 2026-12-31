"""Check the published identities of skills in a TJentic plugin."""

import argparse
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from ruamel.yaml import YAML
from ruamel.yaml.error import MarkedYAMLError, YAMLError
from tomlkit.exceptions import TOMLKitError

from repo_standards.cli import update
from repo_standards.errors import RepoStandardsError
from repo_standards.plugin_layout import (
    Skill,
    find_skills,
    manifest_problems,
    missing_core_conventions,
    plugin_roots,
    root_problems,
)
from repo_standards.plugins import Catalog, published_catalog

SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
# A fence may open on a list item and sit indented; a closer may be longer.
FENCE = re.compile(
    r"^[ \t]*(?:(?:[-*+]|\d+[.)])[ \t]+)?(`{3,}|~{3,}).*?^[ \t]*\1[`~]*[ \t]*$",
    re.MULTILINE | re.DOTALL,
)
LINK = re.compile(r"\]\(<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\)")
# Neither the action nor a prefix is something, anything, nothing or everything.
_NOT_A_THING = r"(?!(?i:(?:some|any|no|every)thing)\b)"
# The action is an -ing word after any hyphenated prefix such as e2e- or CI-.
# It has a vowel before the ing or holds an acronym, as SSHing or gRPCing do.
TRIGGER = re.compile(
    rf"Use when (?:{_NOT_A_THING}\w+-)*{_NOT_A_THING}"
    r"(?:\w*[aeiouyAEIOUY]\w*|\w*[A-Z]{2,}\w*)ing\b"
)
# Claude Code drops descriptions when its skill listing outgrows its budget.
DESCRIPTION_LIMIT = 250
TEMPLATE = "template"


class PluginCheckError(RepoStandardsError):
    """A plugin breaks the layout or skill rules; the message lists each one."""


@dataclass(frozen=True, slots=True)
class Report:
    """What a passing check found: each published skill, and what to improve."""

    identities: list[str]
    warnings: list[str]


def frontmatter(path: Path) -> dict[object, object]:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise ValueError(f"{path}: missing YAML frontmatter")
    end = lines.index("---", 1)
    # YAML 1.2 keeps `yes` and `on` as strings, and refuses a key named twice in a mapping.
    reader = YAML(typ="safe", pure=True)
    try:
        fields = reader.load("\n".join(lines[1:end]))
    except MarkedYAMLError as error:
        line = error.problem_mark.line + 2 if error.problem_mark else 1
        problem = error.problem
        if error.context:
            opened = error.context_mark.line + 2 if error.context_mark else line
            problem = f"{error.context} at line {opened}: {problem}"
        raise ValueError(f"{path}:{line}: {problem}") from error
    except YAMLError as error:
        raise ValueError(f"{path}: {error}") from error
    if not isinstance(fields, dict) or not any(
        line.strip() for line in lines[end + 1 :]
    ):
        raise ValueError(f"{path}: expected skill metadata and instructions")
    return fields


def pointers(root: Path, plugin: Path, skill: Path) -> list[str]:
    """List links from a skill to Markdown in its repository outside the plugin's skills/.

    A host loads only the skill's body and reads a linked file only if the model
    chooses to, so a rule kept elsewhere in the repository can be skipped.
    """
    text = FENCE.sub("", skill.read_text(encoding="utf-8"))
    found = []
    for target in LINK.findall(text):
        path = target.partition("#")[0]
        if not path or "://" in path or path.startswith("mailto:"):
            continue
        resolved = (skill.parent / path).resolve()
        if (
            resolved.is_relative_to(root.resolve())
            and not resolved.is_relative_to((plugin / "skills").resolve())
            and (resolved.suffix == ".md" or any(resolved.glob("*.md")))
        ):
            found.append(target)
    return found


def description_problems(path: Path, description: str) -> list[str]:
    """Rules broken by a description, the text a host matches to load the skill."""
    problems = []
    description = description.strip()
    if not TRIGGER.match(description):
        problems.append(
            f"{path}: start the description with 'Use when' and the agent's "
            "action, a word ending in 'ing' with a vowel or two capitals before "
            "it, such as 'Use when writing' or 'Use when SSHing'"
        )
    if len(description) > DESCRIPTION_LIMIT:
        problems.append(
            f"{path}: shorten the description to {DESCRIPTION_LIMIT} characters, "
            f"from {len(description)}"
        )
    return problems


def is_language_repository(catalog: Catalog, repository: str) -> bool:
    """A language's root plugin is the one the marketplace selects from file names."""
    return any(
        plugin.repository == repository and not plugin.path and plugin.match
        for plugin in catalog.plugins.values()
    )


def _metadata_problems(path: Path, metadata: object) -> list[str]:
    """A skill's metadata may only mark it always-on and say what it covers.

    `always-on` puts its text in every agent's instructions where the agent's tooling
    reads the mark: `true` or `false`, plain or quoted. `covers-files` and
    `covers-commands` name the files an agent writes and the commands it runs that
    the skill covers.
    """
    if not isinstance(metadata, dict):
        return [f"{path}: metadata is a mapping"]
    problems = []
    allowed = {"always-on", "covers-files", "covers-commands"}
    if extra := sorted(map(str, set(metadata) - allowed)):
        problems.append(
            f"{path}: metadata holds only always-on, covers-files and "
            "covers-commands, not " + ", ".join(extra)
        )
    mark = metadata.get("always-on", False)
    if not isinstance(mark, bool) and mark not in ("true", "false"):
        problems.append(f"{path}: metadata.always-on is true or false")
    for key in ("covers-files", "covers-commands"):
        if key in metadata:
            problems.extend(_covers_problems(path, key, metadata[key]))
    return problems


def _covers_problems(path: Path, key: str, value: object) -> list[str]:
    """Rules broken by one of the keys that say what a skill covers.

    A file pattern is matched from the repository's root with `/` on every system,
    and has no braces.
    """
    entries = value if isinstance(value, list) else [value]
    named = [entry for entry in entries if isinstance(entry, str) and entry.strip()]
    if not entries or len(named) != len(entries):
        return [f"{path}: metadata.{key} is a string or a list of strings, none empty"]
    if key != "covers-files":
        return []
    return [
        f"{path}: write the file pattern {pattern!r} from the repository's root, "
        "such as 'src/**/*.rs', with no '\\', no '{', no space around it and no "
        "empty, '.' or '..' part"
        for pattern in named
        if pattern != pattern.strip()
        or "\\" in pattern
        or "{" in pattern
        or not {"", ".", ".."}.isdisjoint(pattern.split("/"))
    ]


def skill_problems(root: Path, plugin: Path, namespace: str, skill: Skill) -> list[str]:
    path = skill.path
    try:
        fields = frontmatter(path)
    except ValueError as error:
        return [str(error)]
    problems: list[str] = []
    if extra := sorted(map(str, set(fields) - {"name", "description", "metadata"})):
        problems.append(
            f"{path}: frontmatter holds only name, description and metadata, not "
            + ", ".join(extra)
        )
    if "metadata" in fields:
        problems.extend(_metadata_problems(path, fields["metadata"]))
    if (
        fields.get("name") != skill.name
        or not SLUG.fullmatch(skill.name)
        or len(skill.name) > 64
    ):
        problems.append(f"{path}: use a valid skill name matching its directory")
    if f"-{namespace}-" in f"-{skill.name}-":
        problems.append(f"{namespace}:{skill.name} repeats the plugin namespace")
    description = fields.get("description")
    if not isinstance(description, str) or not description.strip():
        problems.append(f"{path}: describe when to use the skill")
    else:
        problems.extend(description_problems(path, description))
    if linked := pointers(root, plugin, path):
        problems.append(
            f"{path}: put the rule in this skill instead of linking to "
            + ", ".join(linked)
        )
    return problems


def plugin_problems(root: Path, plugin: Path) -> tuple[list[Skill], list[str]]:
    """Every skill a plugin publishes and every rule it breaks."""
    skills, problems = find_skills(plugin)
    if not skills:
        problems.append(
            f"{plugin}: expected at least one skills/conventions/<name>/SKILL.md "
            "or skills/tasks/<name>/SKILL.md"
        )
    namespace = plugin.name
    problems.extend(
        manifest_problems(plugin, namespace, sorted({s.kind for s in skills}))
    )
    for skill in skills:
        problems.extend(skill_problems(root, plugin, namespace, skill))
    for name in sorted({s.name for s in skills}):
        if len(same := [s.path for s in skills if s.name == name]) > 1:
            problems.append(
                f"{namespace}:{name} is defined in {len(same)} places: "
                + ", ".join(str(path) for path in same)
            )
    return skills, problems


def _main_plugin(owner: str, name: str) -> str:
    """The plugin a repository must publish: its own name, with two exceptions.

    `plugin-template` publishes `template`. `standards` names no subject, so that
    repository publishes its owner's plugin.
    """
    if name == "plugin-template":
        return TEMPLATE
    if name != "standards":
        return name
    if not owner:
        raise PluginCheckError(
            "standards publishes the plugin named for its owner: "
            "pass --repository-name <owner>/standards"
        )
    return owner


def check(root: Path, repository: str, catalog: Catalog) -> Report:
    """Check every plugin under `plugins/`, and that the main one is there.

    `repository` is the GitHub repository's name, with or without its owner. GitHub
    ignores its case, and plugin names are lowercase.
    """
    owner, _, name = repository.lower().rpartition("/")
    namespace = _main_plugin(owner, name)
    identities: list[str] = []
    warnings: list[str] = []
    problems = root_problems(root)
    conventions = root / "standards" / "convention"
    if conventions.is_dir() and any(conventions.iterdir()):
        problems.append(
            f"{conventions}: move each convention into the SKILL.md that applies it"
        )
    plugins = plugin_roots(root)
    if root / "plugins" / namespace not in plugins:
        problems.append(
            f"{root / 'plugins' / namespace}: {repository} publishes the plugin "
            f"{namespace!r}, so it belongs here"
        )
    for plugin in plugins:
        skills, found = plugin_problems(root, plugin)
        problems.extend(found)
        identities.extend(f"{plugin.name}:{skill.name}" for skill in skills)
        if (
            plugin.name == namespace
            and skills
            and is_language_repository(catalog, name)
            and (missing := missing_core_conventions(skills))
        ):
            warnings.append(
                f"{namespace} lacks the core conventions: " + ", ".join(missing)
            )
    if problems:
        raise PluginCheckError("\n".join(problems))
    return Report(identities, warnings)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "--repository-name",
        help="GitHub repository name, as NAME or OWNER/NAME; "
        "a repository named standards needs its owner",
    )
    parser.add_argument("--select", action="append", default=[])
    args = parser.parse_args()
    try:
        catalog = published_catalog()
        report = check(
            args.root, args.repository_name or args.root.resolve().name, catalog
        )
        for warning in report.warnings:
            print(f"warning: {warning}", file=sys.stderr)
        # A publisher selects the template, so its tasks load where skills are written.
        selected = list(dict.fromkeys([*args.select, TEMPLATE]))
        if not update(args.root.resolve(), catalog, selected, False):
            fix = ["repo-standards", "apply", str(args.root)]
            for entry in selected:
                fix.extend(["--select", entry])
            raise ValueError("Run " + shlex.join(fix))
    except (
        RepoStandardsError,
        OSError,
        ValueError,
        TypeError,
        TOMLKitError,
        subprocess.CalledProcessError,
    ) as error:
        print(error, file=sys.stderr)
        return 1
    print("\n".join(report.identities))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
