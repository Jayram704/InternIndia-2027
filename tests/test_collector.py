from dataclasses import replace

import pytest

from internindia.collector import (
    CollectionConfig,
    ConfigurationError,
    collect_postings,
    run_collection,
)


def config(**overrides: object) -> CollectionConfig:
    values: dict[str, object] = {
        "database_path": ":memory:",
        "greenhouse_boards": (),
        "lever_sites": (),
        "ashby_boards": (),
        "adzuna_app_id": "",
        "adzuna_app_key": "",
        "adzuna_search_terms": (),
        "dry_run": True,
    }
    values.update(overrides)
    return CollectionConfig(**values)  # type: ignore[arg-type]


def test_requires_both_adzuna_credentials() -> None:
    with pytest.raises(ConfigurationError):
        collect_postings(
            config(adzuna_app_id="only-id"),
            fetch=lambda _: {},
        )


def test_dry_run_fetches_without_constructing_database(tmp_path) -> None:
    cfg = replace(
        config(),
        greenhouse_boards=(("acme", "Acme"),),
        database_path=str(tmp_path / "must-not-exist.sqlite3"),
    )
    summary = run_collection(
        cfg,
        fetch=lambda _: {"jobs": []},
    )

    assert summary["fetched"] == 0
    assert not tmp_path.joinpath("must-not-exist.sqlite3").exists()
