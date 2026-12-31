from dataclasses import replace

import pytest

from internindia.collector import (
    CollectionConfig,
    ConfigurationError,
    collect_postings,
    load_config,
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


def test_default_config_uses_verified_public_india_feeds(monkeypatch) -> None:
    for key in (
        "GREENHOUSE_BOARDS",
        "LEVER_SITES",
        "ASHBY_BOARDS",
        "ADZUNA_APP_ID",
        "ADZUNA_APP_KEY",
    ):
        monkeypatch.delenv(key, raising=False)

    loaded = load_config()

    assert loaded.greenhouse_boards == (
        ("enterpret", "Enterpret"),
        ("instawork", "Instawork"),
    )
    assert loaded.lever_sites == (("Wayground", "Wayground"),)
    assert loaded.ashby_boards == (("sarvam", "Sarvam"), ("span", "SPAN"))


def test_public_feed_defaults_can_be_disabled_explicitly(monkeypatch) -> None:
    monkeypatch.setenv("GREENHOUSE_BOARDS", "")
    monkeypatch.setenv("LEVER_SITES", "")
    monkeypatch.setenv("ASHBY_BOARDS", "")

    loaded = load_config()

    assert loaded.greenhouse_boards == ()
    assert loaded.lever_sites == ()
    assert loaded.ashby_boards == ()


def test_collects_all_configured_public_feed_defaults(monkeypatch) -> None:
    for key in ("GREENHOUSE_BOARDS", "LEVER_SITES", "ASHBY_BOARDS"):
        monkeypatch.delenv(key, raising=False)
    requested: list[str] = []

    def fake_fetch(url: str) -> object:
        requested.append(url)
        if "boards-api.greenhouse.io" in url:
            return {
                "jobs": [
                    {
                        "id": 1,
                        "title": "Engineering Intern",
                        "location": {"name": "Bengaluru"},
                        "absolute_url": "https://jobs.example/greenhouse",
                    }
                ]
            }
        if "api.lever.co" in url:
            return [
                {
                    "id": "lever-1",
                    "text": "Software Engineer, Intern",
                    "categories": {"location": "Bangalore"},
                    "hostedUrl": "https://jobs.example/lever",
                }
            ]
        return {
            "jobs": [
                {
                    "title": "Finance Intern",
                    "location": "Bengaluru",
                    "isListed": True,
                    "jobUrl": "https://jobs.example/ashby",
                    "applyUrl": "https://jobs.example/ashby",
                }
            ]
        }

    jobs = collect_postings(load_config(), fetch=fake_fetch)

    assert len(requested) == 5
    assert any("/boards/enterpret/jobs" in url for url in requested)
    assert any("/boards/instawork/jobs" in url for url in requested)
    assert any("/postings/Wayground" in url for url in requested)
    assert any("/job-board/sarvam?" in url for url in requested)
    assert any("/job-board/span?" in url for url in requested)
    assert len(jobs) == 5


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
