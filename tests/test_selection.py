import json
import tomllib
from pathlib import Path

import pytest
import tomlkit

from repo_standards.plugins import Catalog
from repo_standards.selection import (
    CLAUDE,
    CODEX,
    SelectionError,
    required_entries,
    retire,
    settings_updates,
    starter_files,
    with_dependencies,
)


def test_required_entries_select_a_detected_plugin(catalog: Catalog) -> None:
    required = required_entries(["Cargo.toml", "src/lib.rs"], catalog, [])
    assert required[CLAUDE] == {
        "extraKnownMarketplaces": {
            "tommystandards": {
                "source": {"source": "github", "repo": "tommystandards/marketplace"}
            }
        },
        "enabledPlugins": {"rust@tommystandards": True},
    }
    assert required[CODEX] == {
        "marketplaces": {
            "tommystandards": {
                "source_type": "git",
                "source": "https://github.com/tommystandards/marketplace.git",
            }
        },
        "plugins": {"rust@tommystandards": {"enabled": True}},
    }


def test_required_entries_enable_dependencies_for_both_hosts(catalog: Catalog) -> None:
    required = required_entries([], catalog, ["diesel"])
    assert set(required[CLAUDE]["enabledPlugins"]) == {
        "diesel@tommystandards",
        "rust@tommystandards",
    }
    assert set(required[CODEX]["plugins"]) == {
        "diesel@tommystandards",
        "rust@tommystandards",
    }


def test_required_entries_select_nothing_without_a_match(catalog: Catalog) -> None:
    assert required_entries(["README.md"], catalog, []) == {}


def test_required_entries_reject_an_unknown_plugin(catalog: Catalog) -> None:
    with pytest.raises(
        SelectionError, match="Unknown plugins: ruts. Choose from: .*rust"
    ):
        required_entries([], catalog, ["ruts"])


def test_with_dependencies_follows_dependencies_of_dependencies(tmp_path: Path) -> None:
    listing = tmp_path / "plugins.toml"
    listing.write_text(
        'name = "t"\ndisplay-name = "T"\nowner = "T"\ndescription = "d"\n'
        '[plugins.top]\nrepository = "r"\ndependencies = ["middle"]\n'
        '[plugins.middle]\nrepository = "r"\ndependencies = ["base"]\n'
        '[plugins.base]\nrepository = "r"\n'
        '[plugins.other]\nrepository = "r"\n',
        encoding="utf-8",
    )
    assert with_dependencies(Catalog.read(listing), ["top"]) == [
        "base",
        "middle",
        "top",
    ]


def test_retire_removes_only_the_per_publisher_marketplaces() -> None:
    settings = {
        "extraKnownMarketplaces": {
            "tjentic-python": {},
            "team": {},
            "tommystandards": {},
        },
        "enabledPlugins": {
            "python@tjentic-python": True,
            "rust@tjentic-rust": False,
            "tool@team": True,
            "python@tommystandards": True,
        },
        "model": "opus",
    }
    assert retire(settings, "extraKnownMarketplaces", "enabledPlugins") == [
        "extraKnownMarketplaces.tjentic-python",
        "enabledPlugins.python@tjentic-python",
        "enabledPlugins.rust@tjentic-rust",
    ]
    assert settings == {
        "extraKnownMarketplaces": {"team": {}, "tommystandards": {}},
        "enabledPlugins": {"tool@team": True, "python@tommystandards": True},
        "model": "opus",
    }


def test_render_updates_replace_a_retired_entry_and_keep_other_settings(
    catalog: Catalog,
) -> None:
    existing = {
        CLAUDE: json.dumps(
            {
                "extraKnownMarketplaces": {
                    "tjentic-python": {
                        "source": {
                            "source": "github",
                            "repo": "tommystandards/python",
                        }
                    },
                    "team": {"source": {"source": "github", "repo": "team/plugins"}},
                },
                "enabledPlugins": {"python@tjentic-python": True, "x@team": False},
            }
        ),
        CODEX: (
            "# keep this comment\n"
            '[marketplaces.tjentic-python]\nsource_type = "git"\n'
            'source = "https://github.com/tommystandards/python.git"\n'
            '[marketplaces.team]\nsource_type = "git"\nsource = "https://example.org/t.git"\n'
            '[plugins."python@tjentic-python"]\nenabled = true\n'
            '[plugins."x@team"]\nenabled = false\n'
        ),
    }
    updates = settings_updates(["a.py"], existing, catalog=catalog)
    claude = json.loads(updates[CLAUDE])
    assert set(claude["extraKnownMarketplaces"]) == {"team", "tommystandards"}
    assert claude["enabledPlugins"] == {"x@team": False, "python@tommystandards": True}
    codex = tomlkit.parse(updates[CODEX])
    assert set(codex["marketplaces"]) == {"team", "tommystandards"}
    assert codex["plugins"] == {
        "x@team": {"enabled": False},
        "python@tommystandards": {"enabled": True},
    }
    assert "# keep this comment" in updates[CODEX]
    assert settings_updates(["a.py"], updates, catalog=catalog) == {}


def test_render_updates_report_a_conflicting_marketplace(
    catalog: Catalog,
) -> None:
    existing = {
        CLAUDE: json.dumps(
            {
                "extraKnownMarketplaces": {
                    "tommystandards": {"source": {"source": "directory", "path": "/x"}}
                }
            }
        )
    }
    with pytest.raises(
        SelectionError,
        match='Conflicting marketplace setting at .*: expected "github"',
    ):
        settings_updates(["a.py"], existing, catalog=catalog)


@pytest.mark.parametrize("organization", ["tjentic", "tommystandards"])
def test_render_updates_move_the_marketplace_from_its_former_name(
    catalog: Catalog, organization: str
) -> None:
    existing = {
        CLAUDE: json.dumps(
            {
                "extraKnownMarketplaces": {
                    "tjentic": {
                        "source": {
                            "source": "github",
                            "repo": f"{organization}/marketplace",
                        }
                    }
                },
                "enabledPlugins": {"python@tjentic": True, "learning@tjentic": False},
            }
        ),
        CODEX: '[marketplaces.tjentic]\nsource_type = "git"\n'
        f'source = "https://github.com/{organization}/marketplace.git"\n\n'
        '[plugins."python@tjentic"]\nenabled = true\n',
    }
    updates = settings_updates(["a.py"], existing, catalog=catalog)
    claude = json.loads(updates[CLAUDE])
    assert set(claude["extraKnownMarketplaces"]) == {"tommystandards"}
    assert claude["extraKnownMarketplaces"]["tommystandards"]["source"]["repo"] == (
        "tommystandards/marketplace"
    )
    assert claude["enabledPlugins"] == {
        "python@tommystandards": True,
        "learning@tommystandards": False,
    }
    codex = tomllib.loads(updates[CODEX])
    assert set(codex["marketplaces"]) == {"tommystandards"}
    assert codex["marketplaces"]["tommystandards"]["source"] == (
        "https://github.com/tommystandards/marketplace.git"
    )
    assert set(codex["plugins"]) == {"python@tommystandards"}
    assert settings_updates(["a.py"], updates, catalog=catalog) == {}


def test_render_updates_keep_another_marketplace_under_the_former_name(
    catalog: Catalog,
) -> None:
    existing = {
        CLAUDE: json.dumps(
            {
                "extraKnownMarketplaces": {
                    "tjentic": {"source": {"source": "github", "repo": "other/plugins"}}
                },
                "enabledPlugins": {"tool@tjentic": True},
            }
        )
    }
    updates = settings_updates(["a.py"], existing, catalog=catalog)
    claude = json.loads(updates[CLAUDE])
    assert claude["extraKnownMarketplaces"]["tjentic"]["source"]["repo"] == (
        "other/plugins"
    )
    assert claude["enabledPlugins"] == {
        "tool@tjentic": True,
        "python@tommystandards": True,
    }


@pytest.mark.parametrize(
    "address",
    [
        "https://github.com/tjentic/marketplace",
        "git@github.com:tjentic/marketplace.git",
        "ssh://git@github.com/tommystandards/marketplace.git",
        "https://github.com/TJentic/marketplace.git",
    ],
)
def test_render_updates_keep_a_moved_declarations_other_settings(
    catalog: Catalog, address: str
) -> None:
    existing = {
        CLAUDE: json.dumps(
            {
                "extraKnownMarketplaces": {
                    "tjentic": {
                        "source": {"source": "git", "url": address, "ref": "main"},
                        "autoUpdate": True,
                    }
                }
            }
        ),
        CODEX: "[marketplaces.tjentic]\n"
        f'source_type = "git"\nsource = "{address}"\nref = "main"\n',
    }
    updates = settings_updates(["a.py"], existing, catalog=catalog)
    claude = json.loads(updates[CLAUDE])["extraKnownMarketplaces"]
    assert claude == {
        "tommystandards": {
            "source": {
                "source": "github",
                "repo": "tommystandards/marketplace",
                "ref": "main",
            },
            "autoUpdate": True,
        }
    }
    assert tomllib.loads(updates[CODEX])["marketplaces"] == {
        "tommystandards": {
            "source_type": "git",
            "source": "https://github.com/tommystandards/marketplace.git",
            "ref": "main",
        }
    }


def test_settings_move_even_when_nothing_is_selected(catalog: Catalog) -> None:
    existing = {CODEX: '[plugins."learning@tjentic"]\nenabled = true\n'}
    updates = settings_updates(["notes.txt"], existing, catalog=catalog)
    assert list(updates) == [CODEX]
    assert tomllib.loads(updates[CODEX]) == {
        "plugins": {"learning@tommystandards": {"enabled": True}}
    }


def test_nothing_moves_where_the_current_name_is_another_marketplace(
    catalog: Catalog,
) -> None:
    existing = {
        CODEX: "[marketplaces.tommystandards]\n"
        'source_type = "local"\nsource = "/srv/plugins"\n'
        "[marketplaces.tjentic]\n"
        'source_type = "git"\n'
        'source = "https://github.com/tjentic/marketplace.git"\n'
        '[plugins."learning@tjentic"]\nenabled = true\n'
    }
    assert settings_updates(["notes.txt"], existing, catalog=catalog) == {}


def test_retired_entries_stay_where_nothing_replaces_them(catalog: Catalog) -> None:
    existing = {
        CODEX: '[plugins."docs@tjentic-documentation"]\nenabled = true\n'
        '[plugins."learning@tjentic"]\nenabled = true\n'
    }
    updates = settings_updates(["notes.txt"], existing, catalog=catalog)
    assert set(tomllib.loads(updates[CODEX])["plugins"]) == {
        "docs@tjentic-documentation",
        "learning@tommystandards",
    }


def test_render_updates_move_plugins_a_file_names_without_a_declaration(
    catalog: Catalog,
) -> None:
    existing = {CODEX: '[plugins."learning@tjentic"]\nenabled = false\n'}
    updates = settings_updates(["a.py"], existing, catalog=catalog)
    plugins = tomllib.loads(updates[CODEX])["plugins"]
    assert plugins["learning@tommystandards"] == {"enabled": False}
    assert "learning@tjentic" not in plugins


def test_starter_files_carry_the_selection_into_the_workflow(catalog: Catalog) -> None:
    files = starter_files(["Cargo.toml"], catalog=catalog, selected=["learning"])
    assert set(files) == {CLAUDE, CODEX, ".github/workflows/repository-standards.yml"}
    assert "learning@tommystandards" in files[CLAUDE]
    assert "select: learning" in files[".github/workflows/repository-standards.yml"]
