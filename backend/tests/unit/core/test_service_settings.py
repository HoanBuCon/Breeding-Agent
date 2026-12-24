"""Each service starts without the secrets of the other (FR-SVC-06)."""

import pytest
from pydantic import ValidationError

from helpdesk.core.config import AgentSettings, DatabaseSide, Settings
from helpdesk.core.errors import MissingSettingsError

KEY = "k" * 32
NAMES = ("DB_APP_PASSWORD", "DB_OWNER_PASSWORD", "DB_ADMIN_PASSWORD", "APP_SECRET_KEY")
AGENT_NAMES = ("AGENT_DB_APP_PASSWORD", "AGENT_DB_OWNER_PASSWORD", "LLM_API_KEY")


@pytest.fixture(autouse=True)
def no_environment(monkeypatch):
    for name in (*NAMES, *AGENT_NAMES, "AGENT_DB_NAME", "AGENT_BASE_URL", "INTERNAL_API_KEY"):
        monkeypatch.delenv(name, raising=False)


def test_agent_67_starts_without_any_secret_of_core_and_keeps_none_it_was_given():
    alone = AgentSettings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        agent_db_name="helpdesk_agent",
        internal_api_key=KEY,
    )
    given = AgentSettings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        agent_db_name="helpdesk_agent",
        db_app_password="core-app",
        db_owner_password="core-owner",
        db_admin_password="admin",
    ).without_core_database()

    assert not hasattr(alone, "app_secret_key")
    for settings in (alone, given):
        secrets = (
            settings.db_app_password,
            settings.db_owner_password,
            settings.db_admin_password,
        )
        assert [s.get_secret_value() for s in secrets] == ["", "", ""]


def test_core_starts_without_the_secrets_of_agent_67():
    settings = Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        db_app_password="core-app",
        app_secret_key=KEY,
        agent_base_url="http://agent67:8001",
        internal_api_key=KEY,
        agent_db_name="helpdesk_agent",
    )

    assert settings.llm_api_key.get_secret_value() == ""
    with pytest.raises(MissingSettingsError, match="AGENT_DB_APP_PASSWORD"):
        settings.db_url("app", "helpdesk_agent", side=DatabaseSide.AGENT)
    with pytest.raises(MissingSettingsError, match="DB_ADMIN_PASSWORD"):
        settings.db_url("admin")


@pytest.mark.parametrize(
    "changes",
    [
        {"internal_api_key": "too-short-secret"},
        {"agent_base_url": "http://agent67:8001"},
        {"agent_db_name": "helpdesk", "db_name": "helpdesk"},
    ],
)
def test_an_unsafe_split_is_refused_without_repeating_the_value(changes):
    with pytest.raises(ValidationError) as refused:
        Settings(
            _env_file=None,  # pyright: ignore[reportCallIssue]
            db_app_password="core-app",
            app_secret_key=KEY,
            **changes,
        )

    assert "too-short-secret" not in str(refused.value)
