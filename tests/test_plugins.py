from collections.abc import Callable
from pathlib import Path

import pytest

from repo_standards.plugins import PluginListError, published_catalog


def test_published_catalog_reads_the_marketplace_list() -> None:
    catalog = published_catalog()
    assert catalog.name == "tommystandards"
    assert catalog.plugins["diesel"].dependencies == ("rust",)


LISTING = """\
name = "tommystandards"
display-name = "tommystandards"
owner = "tommystandards"
description = "A list."

[plugins.rust]
repository = "rust"

[plugins.diesel]
repository = "rust"
dependencies = ["rust"]
"""


@pytest.mark.parametrize(
    "listing",
    [
        LISTING + 'license = "MIT"\n',
        "schema = 2\n" + LISTING,
        LISTING.replace('owner = "tommystandards"', 'owner = "someone-new"'),
    ],
    ids=["plugin-field", "top-level-field", "owner-value"],
)
def test_published_catalog_ignores_what_it_does_not_use(
    publish: Callable[[str | bytes | None], None], listing: str
) -> None:
    publish(listing)
    assert published_catalog().plugins["diesel"].dependencies == ("rust",)


@pytest.mark.parametrize(
    ("used", "broken", "problem"),
    [
        ('name = "tommystandards"\ndisplay', "display", r"name\s+Field required"),
        (
            'repository = "rust"\ndependencies',
            "dependencies",
            r"plugins\.diesel\.repository\s+Field required",
        ),
        (
            'dependencies = ["rust"]',
            'dependencies = "rust"',
            r"plugins\.diesel\.dependencies\s+Input should be a valid tuple",
        ),
        (
            'dependencies = ["rust"]',
            'dependencies = ["ruts"]',
            "diesel depends on unknown ruts",
        ),
        (
            'dependencies = ["rust"]',
            "match = [1]",
            r"plugins\.diesel\.match\.0\s+Input should be a valid string",
        ),
        (
            'dependencies = ["rust"]',
            'match = [""]',
            r"plugins\.diesel\.match\.0\s+String should have at least 1 character",
        ),
        (
            'dependencies = ["rust"]',
            "path = 1",
            r"plugins\.diesel\.path\s+Input should be a valid string",
        ),
    ],
)
def test_published_catalog_refuses_a_used_field_it_cannot_read(
    publish: Callable[[str | bytes | None], None], used: str, broken: str, problem: str
) -> None:
    publish(LISTING.replace(used, broken))
    with pytest.raises(PluginListError, match=problem):
        published_catalog()


@pytest.mark.parametrize(
    ("listing", "problem"),
    [
        ("name = [", "Invalid value"),
        ('name = "caf\xe9"'.encode("latin-1"), "can't decode byte"),
        (None, "No such file"),
    ],
    ids=["invalid-toml", "invalid-utf-8", "missing"],
)
def test_published_catalog_refuses_a_list_it_cannot_load(
    publish: Callable[[str | bytes | None], None],
    listing: str | bytes | None,
    problem: str,
) -> None:
    publish(listing)
    with pytest.raises(PluginListError, match=rf"plugins\.toml: .*{problem}"):
        published_catalog()


def test_published_catalog_reports_an_unreachable_marketplace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(
        "GIT_CONFIG_KEY_0", f"url.{(tmp_path / 'missing').as_uri()}.insteadOf"
    )
    with pytest.raises(PluginListError, match="Cannot fetch"):
        published_catalog()
