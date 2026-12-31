from internindia.personal_storage import PersonalRepository
from internindia.profile import ResumeProfile


def test_profile_and_llm_cache_are_saved_in_personal_database(tmp_path) -> None:
    database_path = tmp_path / "personal-profile.sqlite3"
    profile = ResumeProfile(
        name_to_redact="Asha Rao",
        skills=("Python", "SQL"),
        education=("B.Tech",),
        batch_year=2027,
        projects=("Inventory app",),
        redaction_terms=("Asha Rao", "asha@example.com"),
    )

    with PersonalRepository(database_path) as repository:
        repository.save_profile(profile)
        repository.cache_focus_skills("cache-key", ("Python",))

    with PersonalRepository(database_path) as repository:
        assert repository.load_profile() == profile
        assert repository.get_cached_focus_skills("cache-key") == ("Python",)
        assert repository.get_cached_focus_skills("missing") is None
