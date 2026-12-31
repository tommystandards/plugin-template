import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from repo_standards.plugin_layout import CORE_CONVENTIONS
from repo_standards.plugins import Catalog
from repo_standards.skill_names import PluginCheckError, check

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "plugins/template/skills/tasks/new-skill/scripts/check_skills.py"
)


@pytest.mark.parametrize(
    ("plugin", "skill", "declared", "valid"),
    [
        ("documentation", "repository-readme", "repository-readme", True),
        ("docs", "repository-readme", "repository-readme", False),
        (
            "documentation",
            "apply-documentation-standards",
            "apply-documentation-standards",
            False,
        ),
        ("documentation", "repository-readme", "apply", False),
        ("documentation", "", "", False),
    ],
)
def test_published_identity(
    tmp_path: Path,
    make_plugin: Callable[..., Path],
    select_template: Callable[..., None],
    plugin: str,
    skill: str,
    declared: str,
    valid: bool,
) -> None:
    make_plugin(tmp_path, plugin, [f"conventions/{skill}"] if skill else [])
    select_template(tmp_path)
    if skill:
        (
            tmp_path / "plugins" / plugin / "skills/conventions" / skill / "SKILL.md"
        ).write_text(
            f"---\nname: {declared}\n"
            "description: Use when reviewing the README.\n---\nRead the guide.\n",
            encoding="utf-8",
        )
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            str(tmp_path),
            "--repository-name",
            "documentation",
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert (result.returncode == 0) == valid
    if valid:
        assert result.stdout.strip() == f"{plugin}:{skill}"


@pytest.mark.parametrize(
    ("claude_enabled", "codex_enabled", "valid"),
    [
        (True, True, True),
        (False, True, False),
        (True, False, False),
        (None, None, False),
    ],
)
def test_python_hook_requires_project_plugins(
    tmp_path: Path,
    make_plugin: Callable[..., Path],
    claude_enabled: bool | None,
    codex_enabled: bool | None,
    valid: bool,
) -> None:
    make_plugin(tmp_path, "sample", ["tasks/run"])
    template = {"template@tommystandards": True}
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    (hooks / "startup.py").touch()
    plugin = "python@tommystandards"
    if claude_enabled is not None:
        (tmp_path / ".claude").mkdir()
        (tmp_path / ".claude/settings.json").write_text(
            json.dumps(
                {
                    "enabledPlugins": {plugin: claude_enabled, **template},
                    "extraKnownMarketplaces": {
                        "tommystandards": {
                            "source": {
                                "source": "github",
                                "repo": "tommystandards/marketplace",
                            }
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
    if codex_enabled is not None:
        (tmp_path / ".codex").mkdir()
        (tmp_path / ".codex/config.toml").write_text(
            '[marketplaces.tommystandards]\nsource_type = "git"\n'
            'source = "https://github.com/tommystandards/marketplace.git"\n'
            f'[plugins."{plugin}"]\nenabled = {str(codex_enabled).lower()}\n'
            '[plugins."template@tommystandards"]\nenabled = true\n',
            encoding="utf-8",
        )
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path), "--repository-name", "sample"],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert (result.returncode == 0) == valid
    if not valid:
        assert plugin in result.stderr


@pytest.mark.parametrize(
    ("body", "convention", "valid"),
    [
        (
            "# Diagram\n\nDraw in Mermaid. See [layout](../page-layout/SKILL.md).",
            False,
            True,
        ),
        (
            "Read the [diagram rule](../../../../../standards/convention/diagram.md).",
            False,
            False,
        ),
        ('Read [the rule](<../../../../../docs/rule.md#use> "rule").', False, False),
        ("Use the [conventions](../../../../../docs/).", False, False),
        ("Change the [templates](../../../../../src/templates/).", False, True),
        (
            "Read [a reference](references/detail.md) and [docs](https://x.org/a.md).",
            False,
            True,
        ),
        (
            "````markdown\n[Example](../../../../../docs/example.md)\n````\nDraw it.",
            False,
            True,
        ),
        (
            "- ```md\n  [Example](../../../../../docs/example.md)\n  ```\nDraw it.",
            False,
            True,
        ),
        (
            "Steps:\n\n   ```md\n   [Example](../../../../../docs/example.md)\n   ```\n",
            False,
            True,
        ),
        (
            "````md\n```\n[Example](../../../../../docs/example.md)\n```\n````\n",
            False,
            True,
        ),
        (
            "~~~md\n[Example](../../../../../docs/example.md)\n~~~\nDraw it.",
            False,
            True,
        ),
        (
            "```md\nExample\n```\nRead [the rule](../../../../../docs/rule.md).",
            False,
            False,
        ),
        ("# Diagram\n\nDraw in Mermaid.", True, False),
    ],
)
def test_rules_live_in_their_skill(
    tmp_path: Path,
    make_plugin: Callable[..., Path],
    select_template: Callable[..., None],
    body: str,
    convention: bool,
    valid: bool,
) -> None:
    plugin = make_plugin(
        tmp_path, "documentation", ["conventions/diagram", "conventions/page-layout"]
    )
    for name in ("diagram", "page-layout"):
        folder = plugin / "skills/conventions" / name
        (folder / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: Use when writing {name}.\n---\n\n{body}\n",
            encoding="utf-8",
        )
    select_template(tmp_path)
    (plugin / "skills/conventions/diagram/references").mkdir()
    (plugin / "skills/conventions/diagram/references/detail.md").touch()
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/rule.md").touch()
    (tmp_path / "src/templates").mkdir(parents=True)
    (tmp_path / "src/templates/AGENTS.md.in").touch()
    (tmp_path / "standards/convention").mkdir(parents=True)
    if convention:
        (tmp_path / "standards/convention/diagram.md").write_text("# Diagram\n")
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            str(tmp_path),
            "--repository-name",
            "documentation",
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert (result.returncode == 0) == valid, result.stderr


PLACE = "move it to skills/conventions/<name>/SKILL.md or skills/tasks/<name>/SKILL.md"


def failures(root: Path, catalog: Catalog, repository: str = "sample") -> list[str]:
    with pytest.raises(PluginCheckError) as raised:
        check(root, repository, catalog)
    return str(raised.value).splitlines()


def test_check_lists_every_skill_of_every_plugin(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog
) -> None:
    make_plugin(tmp_path, "rust", ["conventions/testing", "tasks/review"])
    make_plugin(
        tmp_path, "diesel", ["conventions/persistence"], ["./skills/conventions/"]
    )
    report = check(tmp_path, "rust", catalog)
    assert report.identities == ["diesel:persistence", "rust:testing", "rust:review"]


@pytest.mark.parametrize(
    "skill",
    ["flat", "conventions/family/member", "other/thing", "tasks/deep/er/nesting"],
)
def test_check_rejects_a_skill_outside_the_two_folders(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog, skill: str
) -> None:
    plugin = make_plugin(tmp_path, "sample", ["conventions/testing", skill])
    assert failures(tmp_path, catalog) == [f"{plugin}/skills/{skill}/SKILL.md: {PLACE}"]


def test_check_reaches_framework_plugins(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog
) -> None:
    make_plugin(tmp_path, "rust", ["conventions/testing"])
    diesel = make_plugin(
        tmp_path,
        "diesel",
        ["conventions/persistence", "flat"],
        ["./skills/conventions/"],
    )
    assert failures(tmp_path, catalog, "rust") == [
        f"{diesel}/skills/flat/SKILL.md: {PLACE}"
    ]


def test_check_requires_the_main_plugin_under_plugins(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog
) -> None:
    make_plugin(tmp_path, "diesel", ["conventions/persistence"])
    [line] = failures(tmp_path, catalog, "rust")
    assert line.startswith(f"{tmp_path}/plugins/rust: rust publishes")


@pytest.mark.parametrize(
    ("repository", "plugin"),
    [
        ("tjentic/standards", "tjentic"),
        ("Example/Standards", "example"),
        ("tommystandards/Rust", "rust"),
        ("tommystandards/rust", "rust"),
        ("rust", "rust"),
        ("tommystandards/plugin-template", "template"),
    ],
)
def test_check_names_the_main_plugin_from_the_repository(
    tmp_path: Path,
    make_plugin: Callable[..., Path],
    catalog: Catalog,
    repository: str,
    plugin: str,
) -> None:
    make_plugin(tmp_path, plugin, ["conventions/testing"])
    assert check(tmp_path, repository, catalog).identities == [f"{plugin}:testing"]


def test_check_rejects_a_plugin_named_standards(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog
) -> None:
    make_plugin(tmp_path, "standards", ["conventions/testing"])
    [line] = failures(tmp_path, catalog, "tjentic/standards")
    assert line.startswith(f"{tmp_path}/plugins/tjentic: tjentic/standards publishes")


def test_check_asks_for_the_owner_of_a_repository_named_standards(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog
) -> None:
    make_plugin(tmp_path, "tjentic", ["conventions/testing"])
    [line] = failures(tmp_path, catalog, "standards")
    assert "--repository-name <owner>/standards" in line


def test_language_repository_named_with_its_owner_is_still_warned(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog
) -> None:
    make_plugin(tmp_path, "python", ["conventions/testing"])
    assert check(tmp_path, "tommystandards/python", catalog).warnings


def test_check_rejects_a_plugin_or_skills_at_the_repository_root(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog
) -> None:
    make_plugin(tmp_path, "sample", ["conventions/testing"])
    root_manifest = tmp_path / ".claude-plugin/plugin.json"
    root_manifest.parent.mkdir()
    root_manifest.write_text('{"name": "sample"}', encoding="utf-8")
    (tmp_path / ".claude-plugin/marketplace.json").write_text("{}", encoding="utf-8")
    root_skill = tmp_path / "skills/testing/SKILL.md"
    root_skill.parent.mkdir(parents=True)
    root_skill.write_text(
        "---\nname: testing\ndescription: Use when writing tests.\n---\nTest it.\n",
        encoding="utf-8",
    )
    assert failures(tmp_path, catalog) == [
        f"{root_manifest}: move the plugin to plugins/<plugin>/",
        f"{root_skill}: move it to plugins/<plugin>/skills/<kind>/<name>/SKILL.md",
    ]


def test_check_names_a_plugin_by_its_folder(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog
) -> None:
    make_plugin(tmp_path, "rust", ["conventions/testing"])
    diesel = make_plugin(tmp_path, "diesel", ["conventions/persistence"])
    for manifest in (".claude-plugin", ".codex-plugin"):
        (diesel / manifest / "plugin.json").write_text(
            json.dumps({"name": "orm", "skills": ["./skills/conventions/"]}),
            encoding="utf-8",
        )
    assert failures(tmp_path, catalog, "rust") == [
        f"{diesel}/{manifest}/plugin.json: expected plugin namespace 'diesel', "
        "found 'orm'"
        for manifest in (".claude-plugin", ".codex-plugin")
    ]


@pytest.mark.parametrize("manifest", [".claude-plugin", ".codex-plugin"])
@pytest.mark.parametrize("missing", ["conventions", "tasks"])
def test_check_requires_each_manifest_to_list_each_folder(
    tmp_path: Path,
    make_plugin: Callable[..., Path],
    catalog: Catalog,
    manifest: str,
    missing: str,
) -> None:
    plugin = make_plugin(tmp_path, "sample", ["conventions/testing", "tasks/review"])
    path = plugin / manifest / "plugin.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["skills"].remove(f"./skills/{missing}/")
    path.write_text(json.dumps(data), encoding="utf-8")
    assert failures(tmp_path, catalog) == [
        f"{path}: list ./skills/{missing}/ in `skills`"
    ]


@pytest.mark.parametrize(
    "listed",
    [
        ["./skills/conventions/", "./skills/tasks/"],
        ["skills/conventions", "skills/tasks"],
        ["./skills/tasks/", "./skills/conventions/", "./skills/extra/"],
    ],
)
def test_check_accepts_equivalent_manifest_paths(
    tmp_path: Path,
    make_plugin: Callable[..., Path],
    catalog: Catalog,
    listed: list[str],
) -> None:
    make_plugin(tmp_path, "sample", ["conventions/testing", "tasks/review"], listed)
    assert check(tmp_path, "sample", catalog).identities == [
        "sample:testing",
        "sample:review",
    ]


def test_check_lists_only_the_folders_a_plugin_has(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog
) -> None:
    make_plugin(tmp_path, "sample", ["conventions/testing"], ["./skills/conventions/"])
    assert check(tmp_path, "sample", catalog).identities == ["sample:testing"]


def test_check_accepts_one_path_string_and_rejects_a_missing_manifest(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog
) -> None:
    plugin = make_plugin(tmp_path, "sample", ["conventions/testing"])
    (plugin / ".claude-plugin/plugin.json").write_text(
        json.dumps({"name": "sample", "skills": "./skills/conventions/"}),
        encoding="utf-8",
    )
    (plugin / ".codex-plugin/plugin.json").unlink()
    assert failures(tmp_path, catalog) == [
        f"{plugin}/.codex-plugin/plugin.json: missing plugin manifest"
    ]


def test_check_allows_only_name_description_and_metadata_in_frontmatter(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog
) -> None:
    plugin = make_plugin(tmp_path, "sample", ["conventions/testing"])
    path = plugin / "skills/conventions/testing/SKILL.md"
    path.write_text(
        "---\nname: testing\ndescription: Use when writing tests.\nkind: convention\n"
        "metadata:\n  owner: me\n  always-on: yes please\n---\nTest it.\n",
        encoding="utf-8",
    )
    assert failures(tmp_path, catalog) == [
        f"{path}: frontmatter holds only name, description and metadata, not kind",
        f"{path}: metadata holds only always-on, covers-files and covers-commands, not owner",
        f"{path}: metadata.always-on is true or false",
    ]


@pytest.mark.parametrize(
    ("metadata", "problem"),
    [
        ("metadata: always-on", ": metadata is a mapping"),
        ("metadata:", ": metadata is a mapping"),
        ("metadata:\n  always-on: yes", ": metadata.always-on is true or false"),
        ("metadata:\n  always-on: 1", ": metadata.always-on is true or false"),
        (
            "metadata:\n  on: true",
            ": metadata holds only always-on, covers-files and covers-commands, not on",
        ),
        (
            "metadata:\n  1: a\n  owner: b",
            ": metadata holds only always-on, covers-files and covers-commands, not 1, owner",
        ),
        (
            "metadata:\n  always-on: true\n  always-on: false",
            (
                ':6: while constructing a mapping at line 5: found duplicate key "always-on" '
                'with value "False" '
                '(original value: "True")'
            ),
        ),
        (
            'note: "never\n  closed',
            ":5: while scanning a quoted scalar at line 4: found unexpected end of stream",
        ),
        ("metadata: &a [*a]", ": metadata is a mapping"),
        (
            "metadata: &a {always-on: *a}",
            ": metadata.always-on is true or false",
        ),
        (
            "kind: &a [*a]",
            ": frontmatter holds only name, description and metadata, not kind",
        ),
    ],
)
def test_check_names_the_file_of_metadata_it_refuses(
    tmp_path: Path,
    make_plugin: Callable[..., Path],
    catalog: Catalog,
    metadata: str,
    problem: str,
) -> None:
    plugin = make_plugin(tmp_path, "sample", ["conventions/testing"])
    path = plugin / "skills/conventions/testing/SKILL.md"
    path.write_text(
        f"---\nname: testing\ndescription: Use when writing tests.\n{metadata}\n---\nTest it.\n",
        encoding="utf-8",
    )
    assert failures(tmp_path, catalog) == [f"{path}{problem}"]


def test_check_names_the_file_of_a_yaml_error_that_has_no_line_mark(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog
) -> None:
    plugin = make_plugin(tmp_path, "sample", ["conventions/testing"])
    path = plugin / "skills/conventions/testing/SKILL.md"
    path.write_text(
        "---\nname: testing\ndescription: Use when writing tests.\nnote: \x07\n---\n"
        "Test it.\n",
        encoding="utf-8",
    )
    assert failures(tmp_path, catalog) == [
        f"{path}: unacceptable character #x0007: special characters are not allowed",
        '  in "<unicode string>", position 57',
    ]


@pytest.mark.parametrize(
    "metadata",
    [
        "metadata:\n  always-on: true",
        "metadata:\n  always-on: false",
        'metadata:\n  always-on: "true"',
        "metadata: {always-on: true}",
        "metadata:\n  always-on: true  # every reply",
    ],
)
def test_check_accepts_a_skill_marked_always_on(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog, metadata: str
) -> None:
    plugin = make_plugin(tmp_path, "sample", ["conventions/testing"])
    path = plugin / "skills/conventions/testing/SKILL.md"
    path.write_text(
        f"---\nname: testing\ndescription: Use when writing tests.\n{metadata}\n---\n"
        "Test it.\n\n    always-on: yes\n",
        encoding="utf-8",
    )
    assert check(tmp_path, "sample", catalog).identities == ["sample:testing"]


@pytest.mark.parametrize(
    "metadata",
    [
        'metadata:\n  covers-files: "**/*.rs"',
        'metadata:\n  covers-files: ["docs/**/*.md", "README.md"]',
        "metadata:\n  covers-commands: git commit",
        'metadata:\n  covers-commands: ["gh", "git checkout -b"]',
        (
            'metadata:\n  always-on: false\n  covers-files: ["src/**"]\n'
            "  covers-commands:\n    - git push"
        ),
    ],
)
def test_check_accepts_a_skill_that_says_what_it_covers(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog, metadata: str
) -> None:
    plugin = make_plugin(tmp_path, "sample", ["conventions/testing"])
    (plugin / "skills/conventions/testing/SKILL.md").write_text(
        f"---\nname: testing\ndescription: Use when writing tests.\n{metadata}\n---\n"
        "Test it.\n",
        encoding="utf-8",
    )
    assert check(tmp_path, "sample", catalog).identities == ["sample:testing"]


@pytest.mark.parametrize("key", ["covers-files", "covers-commands"])
@pytest.mark.parametrize(
    "value", ["", '""', '"  "', "[]", '[""]', "[a, 1]", "true", "{a: b}", "[[a]]"]
)
def test_check_refuses_coverage_that_is_not_strings(
    tmp_path: Path,
    make_plugin: Callable[..., Path],
    catalog: Catalog,
    key: str,
    value: str,
) -> None:
    plugin = make_plugin(tmp_path, "sample", ["conventions/testing"])
    path = plugin / "skills/conventions/testing/SKILL.md"
    path.write_text(
        "---\nname: testing\ndescription: Use when writing tests.\n"
        f"metadata:\n  {key}: {value}\n---\nTest it.\n",
        encoding="utf-8",
    )
    assert failures(tmp_path, catalog) == [
        f"{path}: metadata.{key} is a string or a list of strings, none empty"
    ]


@pytest.mark.parametrize(
    "pattern",
    [
        "/src/**",
        "src\\*.rs",
        "**/*.{ts,tsx}",
        "./src/**",
        "../docs/*.md",
        "src/../docs/*.md",
        "src//*.rs",
        "docs/",
        " src/**",
        "src/** ",
    ],
)
def test_check_refuses_a_file_pattern_that_no_path_matches(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog, pattern: str
) -> None:
    plugin = make_plugin(tmp_path, "sample", ["conventions/testing"])
    path = plugin / "skills/conventions/testing/SKILL.md"
    path.write_text(
        "---\nname: testing\ndescription: Use when writing tests.\n"
        f"metadata:\n  covers-files: ['**/*.rs', '{pattern}']\n---\nTest it.\n",
        encoding="utf-8",
    )
    assert failures(tmp_path, catalog) == [
        (
            f"{path}: write the file pattern {pattern!r} from the repository's root, "
            "such as 'src/**/*.rs', with no '\\', no '{', no space around it and no "
            "empty, '.' or '..' part"
        )
    ]


@pytest.mark.parametrize(
    ("description", "valid"),
    [
        ("Use when writing any Rust function.", True),
        ('"Use when running gh: issues, pull requests or comments."', True),
        ("Use when quoting C++ code. Never use it unasked.", True),
        ("Use when cherry-picking or force-pushing commits.", True),
        ("Use for tests.", False),
        ("Use when the user asks for tests.", False),
        ("Use when using a mock or re-running a job.", True),
        ("Use when syncing files or typing a command.", True),
        ("Use when sshing into a host.", False),
        ("Use when e2e-testing a service or CI-debugging a job.", True),
        ("Use when Dockerizing a service or SSHing into a host.", True),
        ("Use when SOMETHing fails.", False),
        ("Use when GraphQLing a schema, DevOpsing or base64ing data.", True),
        ("Use when snake_casing names.", True),
        ("Use when CI-nothing works.", False),
        ("Use when Adding a skill or Using one.", True),
        ("Use when gRPCing between services or mTLSing them.", True),
        ("Use when snake_case-converting names.", True),
        ("Use when something-breaking changes land.", False),
        ("Use when something goes wrong.", False),
        ("Use when Something fails.", False),
        ("Use when string handling breaks.", False),
        ("Use when Spring beans change.", False),
        ("Apply the testing convention when writing tests.", False),
    ],
)
def test_check_requires_a_description_that_names_the_agents_action(
    tmp_path: Path,
    make_plugin: Callable[..., Path],
    catalog: Catalog,
    description: str,
    valid: bool,
) -> None:
    plugin = make_plugin(tmp_path, "sample", ["conventions/testing"])
    path = plugin / "skills/conventions/testing/SKILL.md"
    path.write_text(
        f"---\nname: testing\ndescription: {description}\n---\nTest it.\n",
        encoding="utf-8",
    )
    if valid:
        check(tmp_path, "sample", catalog)
    else:
        [line] = failures(tmp_path, catalog)
        assert line.startswith(f"{path}: start the description")


@pytest.mark.parametrize(
    ("frontmatter", "valid"),
    [
        ("name: testing\ndescription: Use when writing tests" + "." * 228, True),
        (
            "description: >\n  Use when writing tests" + "." * 228 + "\nname: testing",
            True,
        ),
        ("name: testing\ndescription: Use when writing tests" + "." * 229, False),
    ],
)
def test_check_limits_a_description_to_250_characters(
    tmp_path: Path,
    make_plugin: Callable[..., Path],
    catalog: Catalog,
    frontmatter: str,
    valid: bool,
) -> None:
    plugin = make_plugin(tmp_path, "sample", ["conventions/testing"])
    path = plugin / "skills/conventions/testing/SKILL.md"
    path.write_text(f"---\n{frontmatter}\n---\nTest it.\n", encoding="utf-8")
    if valid:
        check(tmp_path, "sample", catalog)
    else:
        assert failures(tmp_path, catalog) == [
            f"{path}: shorten the description to 250 characters, from 251"
        ]


def test_check_rejects_one_name_in_both_folders(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog
) -> None:
    make_plugin(tmp_path, "sample", ["conventions/review", "tasks/review"])
    [line] = failures(tmp_path, catalog)
    assert line.startswith("sample:review is defined in 2 places")


def test_check_requires_a_skill_in_each_plugin(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog
) -> None:
    make_plugin(tmp_path, "sample", ["conventions/testing"])
    empty = make_plugin(tmp_path, "empty", [])
    assert failures(tmp_path, catalog) == [
        (
            f"{empty}: expected at least one skills/conventions/<name>/SKILL.md "
            "or skills/tasks/<name>/SKILL.md"
        )
    ]


def test_check_reports_every_problem_at_once(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog
) -> None:
    make_plugin(tmp_path, "sample", ["flat", "conventions/testing"], [])
    assert len(failures(tmp_path, catalog)) == 3


def test_language_repository_warns_about_each_missing_core_convention(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog
) -> None:
    present = ["code-style", "testing"]
    make_plugin(
        tmp_path,
        "python",
        [f"conventions/{name}" for name in present] + ["tasks/review"],
    )
    report = check(tmp_path, "python", catalog)
    assert report.warnings == [
        "python lacks the core conventions: "
        + ", ".join(name for name in CORE_CONVENTIONS if name not in present)
    ]
    assert "naming" in report.warnings[0]


def test_language_repository_with_every_core_convention_is_quiet(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog
) -> None:
    make_plugin(tmp_path, "python", [f"conventions/{n}" for n in CORE_CONVENTIONS])
    assert check(tmp_path, "python", catalog).warnings == []


@pytest.mark.parametrize("repository", ["documentation", "unlisted"])
def test_other_repositories_are_not_asked_for_core_conventions(
    tmp_path: Path,
    make_plugin: Callable[..., Path],
    catalog: Catalog,
    repository: str,
) -> None:
    make_plugin(tmp_path, repository, ["conventions/testing"])
    assert check(tmp_path, repository, catalog).warnings == []


def test_a_framework_plugin_is_not_asked_for_core_conventions(
    tmp_path: Path, make_plugin: Callable[..., Path], catalog: Catalog
) -> None:
    make_plugin(tmp_path, "rust", [f"conventions/{n}" for n in CORE_CONVENTIONS])
    make_plugin(
        tmp_path, "diesel", ["conventions/persistence"], ["./skills/conventions/"]
    )
    assert check(tmp_path, "rust", catalog).warnings == []


def test_command_prints_warnings_and_still_passes(
    tmp_path: Path,
    make_plugin: Callable[..., Path],
    select_template: Callable[..., None],
) -> None:
    make_plugin(tmp_path, "python", ["conventions/code-style"])
    select_template(tmp_path, "python")
    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            str(tmp_path),
            "--repository-name",
            "python",
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert result.returncode == 0, result.stderr
    assert "warning: python lacks the core conventions: naming," in result.stderr


@pytest.mark.parametrize("selected", [True, False])
def test_command_requires_the_publisher_to_select_the_template(
    tmp_path: Path,
    make_plugin: Callable[..., Path],
    select_template: Callable[..., None],
    selected: bool,
) -> None:
    make_plugin(tmp_path, "sample", ["conventions/testing"])
    if selected:
        select_template(tmp_path)
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path), "--repository-name", "sample"],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert (result.returncode == 0) == selected, result.stderr
    if not selected:
        assert result.stderr.count("--select template") == 1
