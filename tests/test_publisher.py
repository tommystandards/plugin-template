import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from repo_standards.publisher import (
    AGENTS,
    CLAUDE,
    RENOVATE,
    RENOVATE_PRESET,
    WORKFLOW,
    Publisher,
    PublisherError,
    main,
    template_commit,
)
from repo_standards.selection import SelectionError
from repo_standards.updates import write

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "plugins/template/skills/tasks/new-skill/scripts/check_skills.py"
COMMIT = "b" * 40
NEWER = "c" * 40
# The checkout pin the workflow template holds, which Renovate moves.
CHECKOUT = re.findall(
    r"actions/checkout@([0-9a-f]{40})",
    (ROOT / "src/repo_standards/workflow-templates/skills.yml").read_text(
        encoding="utf-8"
    ),
)[0]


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


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def snapshot(root: Path) -> dict[Path, bytes]:
    return {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}


@pytest.fixture
def publisher(tmp_path: Path, make_plugin: Callable[..., Path]) -> Path:
    make_plugin(tmp_path, "sample", ["conventions/testing"])
    (tmp_path / AGENTS).write_text("# Working on sample\n", encoding="utf-8")
    return tmp_path


def check(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            str(root),
            "--repository-name",
            "sample",
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )


def test_apply_gives_a_bare_publisher_the_whole_shape(publisher: Path) -> None:
    assert check(publisher).returncode == 1
    Publisher(publisher, "sample").apply(COMMIT)
    assert read(publisher / CLAUDE) == "@AGENTS.md\n"
    assert json.loads(read(publisher / RENOVATE))["extends"] == [RENOVATE_PRESET]
    assert f"tommystandards/plugin-template@{COMMIT}\n" in read(publisher / WORKFLOW)
    settings = json.loads(read(publisher / ".claude/settings.json"))
    assert {"template@tommystandards", "python@tommystandards"} <= set(
        settings["enabledPlugins"]
    )
    result = check(publisher)
    assert result.returncode == 0, result.stderr


def test_apply_twice_changes_nothing_the_second_time(publisher: Path) -> None:
    Publisher(publisher, "sample").apply(COMMIT)
    before = snapshot(publisher)
    Publisher(publisher, "sample").apply(COMMIT)
    assert Publisher(publisher, "sample").plan(COMMIT).files == {}
    assert snapshot(publisher) == before


def test_apply_moves_the_template_pin_and_keeps_the_selection(publisher: Path) -> None:
    Publisher(publisher, "sample").apply(COMMIT, ["documentation"])
    Publisher(publisher, "sample").apply(NEWER)
    text = read(publisher / WORKFLOW)
    assert f"tommystandards/plugin-template@{NEWER}\n" in text
    assert text.endswith("select: |\n            documentation\n")


def test_apply_keeps_a_newer_checkout_pin(publisher: Path) -> None:
    Publisher(publisher, "sample").apply(COMMIT)
    path = publisher / WORKFLOW
    path.write_text(read(path).replace(CHECKOUT, NEWER), encoding="utf-8")
    Publisher(publisher, "sample").apply(COMMIT)
    assert f"actions/checkout@{NEWER}\n" in read(path)


def test_apply_with_an_unknown_plugin_writes_nothing(publisher: Path) -> None:
    before = snapshot(publisher)
    with pytest.raises(SelectionError, match="Unknown plugins: rsut"):
        Publisher(publisher, "sample").apply(COMMIT, ["rsut"])
    assert snapshot(publisher) == before


def test_plan_without_a_commit_accepts_the_pinned_one(publisher: Path) -> None:
    Publisher(publisher, "sample").apply(COMMIT)
    path = publisher / WORKFLOW
    path.write_text(read(path).replace(COMMIT, NEWER), encoding="utf-8")
    assert Publisher(publisher, "sample").plan(None).files == {}


@pytest.mark.parametrize(
    ("relative", "text"),
    [
        (CLAUDE, ""),
        (RENOVATE, '{"extends": ["config:recommended"]}\n'),
        (WORKFLOW, "name: Plugin\njobs:\n  skills: {}\n"),
        (".claude/settings.json", "{}\n"),
    ],
)
def test_check_fails_each_drifted_part_until_apply(
    publisher: Path, relative: str, text: str
) -> None:
    Publisher(publisher, "sample").apply(COMMIT)
    (publisher / relative).write_text(text, encoding="utf-8")
    result = check(publisher)
    assert result.returncode == 1
    assert "setup.sh" in result.stderr
    Publisher(publisher, "sample").apply(COMMIT)
    assert check(publisher).returncode == 0


def test_apply_keeps_renovate_s_other_settings(publisher: Path) -> None:
    (publisher / RENOVATE).write_text(
        '{"extends": ["config:recommended"], "labels": ["deps"]}\n', encoding="utf-8"
    )
    Publisher(publisher, "sample").apply(COMMIT)
    assert json.loads(read(publisher / RENOVATE)) == {
        "extends": [RENOVATE_PRESET, "config:recommended"],
        "labels": ["deps"],
    }


def test_plan_reads_files_with_a_byte_order_mark(publisher: Path) -> None:
    (publisher / RENOVATE).write_text(
        f'\ufeff{{"extends": ["{RENOVATE_PRESET}"]}}\n', encoding="utf-8"
    )
    (publisher / CLAUDE).write_text("\ufeff@AGENTS.md\n", encoding="utf-8")
    found = Publisher(publisher, "sample").plan(COMMIT).files
    assert RENOVATE not in found
    assert CLAUDE not in found


def test_plan_refuses_another_renovate_file(publisher: Path) -> None:
    (publisher / ".github").mkdir()
    (publisher / ".github/renovate.json").write_text("{}\n", encoding="utf-8")
    with pytest.raises(PublisherError, match="move the Renovate settings"):
        Publisher(publisher, "sample").plan(COMMIT)


@pytest.mark.parametrize(
    "claude", ["# Working on sample\n", "@AGENTS.md\n\n# Working on sample\n"]
)
def test_plan_moves_claude_md_text_to_a_missing_agents_md(
    publisher: Path, claude: str
) -> None:
    (publisher / AGENTS).unlink()
    (publisher / CLAUDE).write_text(claude, encoding="utf-8")
    found = Publisher(publisher, "sample").plan(COMMIT).files
    assert found[AGENTS] == "# Working on sample\n"
    assert found[CLAUDE] == "@AGENTS.md\n"


def test_plan_leaves_two_instruction_files_to_a_person(publisher: Path) -> None:
    (publisher / CLAUDE).write_text("# Other rules\n", encoding="utf-8")
    with pytest.raises(PublisherError, match="merge its instructions"):
        Publisher(publisher, "sample").plan(COMMIT)


@pytest.mark.parametrize(
    "jobs",
    [
        "  skills: {}\n  checks: {}\n",
        "  skills:\n    name: Check skills\n",
        "  skills:\n    uses: tommystandards/plugin-template/.github/workflows/x.yml@main\n",
        "  skills:\n    steps:\n      - run: uv run pytest\n",
        (
            "  skills:\n    steps:\n      - uses: tommystandards/plugin-template@main\n"
            "        with:\n          check-skills: 'false'\n"
        ),
    ],
)
def test_plan_refuses_a_workflow_it_would_cut(publisher: Path, jobs: str) -> None:
    path = publisher / WORKFLOW
    path.parent.mkdir(parents=True)
    path.write_text("jobs:\n" + jobs, encoding="utf-8")
    with pytest.raises(PublisherError, match="move"):
        Publisher(publisher, "sample").plan(COMMIT)


def test_plan_names_an_action_pinned_to_a_tag(publisher: Path) -> None:
    path = publisher / WORKFLOW
    path.parent.mkdir(parents=True)
    path.write_text(
        "jobs:\n  skills:\n    steps:\n      - uses: actions/checkout@v4\n",
        encoding="utf-8",
    )
    with pytest.raises(PublisherError, match="pin actions/checkout@v4 to a full"):
        Publisher(publisher, "sample").plan(COMMIT)


@pytest.mark.parametrize(
    "workflow",
    [
        "on: [pull_request, merge_group]\njobs:\n  skills: {}\n",
        "on: [push]\njobs:\n  skills:\n    runs-on: ubuntu-latest\n    steps: []\n",
    ],
)
def test_plan_completes_a_workflow_that_holds_part_of_the_template(
    publisher: Path, workflow: str
) -> None:
    path = publisher / WORKFLOW
    path.parent.mkdir(parents=True)
    path.write_text(workflow, encoding="utf-8")
    found = Publisher(publisher, "sample").plan(COMMIT).files
    assert f"tommystandards/plugin-template@{COMMIT}\n" in found[WORKFLOW]


def test_plan_leaves_a_workflow_that_differs_only_in_comments(publisher: Path) -> None:
    Publisher(publisher, "sample").apply(COMMIT)
    path = publisher / WORKFLOW
    path.write_text(
        read(path).replace(f"@{COMMIT}\n", f"@{COMMIT}  # the template\n"),
        encoding="utf-8",
    )
    assert WORKFLOW not in Publisher(publisher, "sample").plan(None).files
    assert check(publisher).returncode == 0


def test_plan_refuses_renovate_settings_in_package_json(publisher: Path) -> None:
    (publisher / "package.json").write_text(
        '{"renovate": {"ignoreDeps": ["left-pad"]}}\n', encoding="utf-8"
    )
    with pytest.raises(PublisherError, match="renovate key of package.json"):
        Publisher(publisher, "sample").plan(COMMIT)


def test_plan_ignores_a_package_json_without_renovate_settings(
    publisher: Path,
) -> None:
    (publisher / "package.json").write_text('{"name": "x"}\n', encoding="utf-8")
    assert RENOVATE in Publisher(publisher, "sample").plan(COMMIT).files


def test_plan_reads_either_spelling_of_the_import(publisher: Path) -> None:
    (publisher / CLAUDE).write_text("@./AGENTS.md\n", encoding="utf-8")
    found = Publisher(publisher, "sample").plan(COMMIT).files
    assert AGENTS not in found
    assert found[CLAUDE] == "@AGENTS.md\n"


def test_plan_tells_a_generated_caller_to_go(publisher: Path) -> None:
    path = publisher / ".github/workflows/repository-standards.yml"
    path.parent.mkdir(parents=True)
    path.write_text(
        "jobs:\n  standards:\n    uses: "
        f"tommystandards/plugin-template/.github/workflows/x.yml@{COMMIT}\n",
        encoding="utf-8",
    )
    with pytest.raises(PublisherError, match="delete a caller"):
        Publisher(publisher, "sample").plan(COMMIT)


def test_plan_refuses_the_action_in_another_workflow(publisher: Path) -> None:
    path = publisher / ".github/workflows/ci.yml"
    path.parent.mkdir(parents=True)
    path.write_text(
        f"jobs:\n  a:\n    steps:\n      - uses: tommystandards/plugin-template@{COMMIT}\n",
        encoding="utf-8",
    )
    with pytest.raises(PublisherError, match="only from skills.yml"):
        Publisher(publisher, "sample").plan(COMMIT)


def test_plan_leaves_the_template_s_own_workflow(publisher: Path) -> None:
    assert WORKFLOW not in Publisher(publisher, "plugin-template").plan(COMMIT).files


@pytest.fixture
def template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    origin = tmp_path_factory.mktemp("origin")
    git(origin, "init", "-q", "-b", "main")
    git(origin, "commit", "-q", "--allow-empty", "-m", "Start")
    clone = tmp_path_factory.mktemp("template") / "plugin-template"
    git(origin.parent, "clone", "-q", str(origin), str(clone))
    return clone


def test_template_commit_is_the_published_main(template: Path) -> None:
    head = subprocess.check_output(
        ["git", "-C", str(template), "rev-parse", "HEAD"], text=True
    )
    assert template_commit(template) == head.strip()


def test_template_commit_refuses_a_local_commit(template: Path) -> None:
    git(template, "commit", "-q", "--allow-empty", "-m", "Local")
    with pytest.raises(PublisherError, match="check out origin/main"):
        template_commit(template)


def test_template_commit_refuses_uncommitted_changes(template: Path) -> None:
    (template / "edit.txt").write_text("x", encoding="utf-8")
    with pytest.raises(PublisherError, match="local changes"):
        template_commit(template)


def test_template_commit_reports_git_s_reason(tmp_path: Path) -> None:
    with pytest.raises(PublisherError, match="not a git repository"):
        template_commit(tmp_path)


def test_plan_refuses_a_trigger_it_would_drop(publisher: Path) -> None:
    Publisher(publisher, "sample").apply(COMMIT)
    path = publisher / WORKFLOW
    path.write_text(
        read(path).replace("merge_group]", "merge_group, schedule]"), encoding="utf-8"
    )
    with pytest.raises(PublisherError, match="move what"):
        Publisher(publisher, "sample").plan(COMMIT)


def test_plan_treats_an_empty_select_as_none(publisher: Path) -> None:
    Publisher(publisher, "sample").apply(COMMIT)
    path = publisher / WORKFLOW
    path.write_text(read(path) + "        with:\n          select:\n", encoding="utf-8")
    assert Publisher(publisher, "sample").plan(COMMIT).plugins == (
        "template",
        "python",
    )


@pytest.mark.parametrize(
    ("uses", "found"),
    [
        (f'"tommystandards/plugin-template@{COMMIT}"', True),
        (f"TommyStandards/Plugin-Template@{COMMIT}", True),
        (f"actions/checkout@{COMMIT} # tommystandards/plugin-template@{COMMIT}", False),
    ],
)
def test_plan_finds_the_action_in_another_workflow_by_its_yaml(
    publisher: Path, uses: str, found: bool
) -> None:
    path = publisher / ".github/workflows/ci.yml"
    path.parent.mkdir(parents=True)
    path.write_text(
        f"jobs:\n  a:\n    steps:\n      - uses: {uses}\n", encoding="utf-8"
    )
    if found:
        with pytest.raises(PublisherError, match="only from skills.yml"):
            Publisher(publisher, "sample").plan(COMMIT)
    else:
        Publisher(publisher, "sample").plan(COMMIT)


def test_apply_writes_nothing_when_a_folder_is_a_file(publisher: Path) -> None:
    (publisher / ".claude").write_text("", encoding="utf-8")
    before = snapshot(publisher)
    with pytest.raises(PublisherError, match="expected a folder"):
        Publisher(publisher, "sample").apply(COMMIT)
    assert snapshot(publisher) == before


def test_apply_restores_the_files_it_wrote_when_a_write_fails(
    publisher: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (publisher / CLAUDE).write_text("# Old\n", encoding="utf-8")
    (publisher / AGENTS).unlink()
    before = snapshot(publisher)

    def fail_on_settings(path: Path, body: str) -> None:
        if path.name == "settings.json":
            raise PermissionError(path)
        write(path, body)

    monkeypatch.setattr("repo_standards.publisher.write", fail_on_settings)
    with pytest.raises(PermissionError):
        Publisher(publisher, "sample").apply(COMMIT)
    assert snapshot(publisher) == before


def test_apply_creates_files_with_the_umask_s_mode(publisher: Path) -> None:
    Publisher(publisher, "sample").apply(COMMIT)
    mask = os.umask(0)
    os.umask(mask)
    assert (publisher / RENOVATE).stat().st_mode & 0o777 == 0o666 & ~mask


def test_main_reports_a_mistyped_publisher_in_one_line(
    template: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        sys,
        "argv",
        ["setup-publisher", str(tmp_path / "typo"), "--template", str(template)],
    )
    assert main() == 1
    error = capsys.readouterr().err
    assert "typo" in error
    assert "Traceback" not in error
