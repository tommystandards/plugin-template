from pathlib import Path

import pytest

from repo_standards.plugins import PluginListError, published_catalog


def test_published_catalog_reads_the_marketplace_list() -> None:
    catalog = published_catalog()
    assert catalog.name == "tommystandards"
    assert catalog.plugins["diesel"].dependencies == ("rust",)


def test_published_catalog_reports_an_unreachable_marketplace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(
        "GIT_CONFIG_KEY_0", f"url.{(tmp_path / 'missing').as_uri()}.insteadOf"
    )
    with pytest.raises(PluginListError, match="Cannot fetch"):
        published_catalog()
