"""ADR-004 item 4: a wrong model name is warned about at startup and never stops it."""

import logging

import pytest

from helpdesk.agent.llm import model_check
from helpdesk.agent.llm.provider import LLMError
from helpdesk.core.config import Settings

KEY = "sk-test-secret"


def settings(key: str = KEY) -> Settings:
    return Settings(
        _env_file=None,  # pyright: ignore[reportCallIssue]
        db_admin_password="x",
        db_owner_password="x",
        db_app_password="x",
        app_secret_key="k" * 32,
        llm_api_key=key,
        llm_model="deepseek-flash",
    )


class Listing:
    def __init__(self, result: list[str] | Exception) -> None:
        self.result = result
        self.timeouts: list[float] = []

    def from_settings(self, given: Settings, *, timeout: float) -> "Listing":
        self.timeouts.append(timeout)
        return self

    def list_models(self) -> list[str]:
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.fixture
def listing(monkeypatch: pytest.MonkeyPatch):
    def install(result: list[str] | Exception) -> Listing:
        fake = Listing(result)
        monkeypatch.setattr(model_check, "OpenAICompatProvider", fake)
        return fake

    return install


def warnings_of(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


def test_a_listed_model_passes_quietly_with_a_short_timeout(listing, caplog):
    fake = listing(["deepseek-flash", "other"])

    model_check.check_configured_model(settings())

    assert warnings_of(caplog) == []
    assert fake.timeouts == [model_check.MODEL_CHECK_TIMEOUT_S]
    assert model_check.MODEL_CHECK_TIMEOUT_S <= 10


def test_an_unknown_model_is_warned_about_by_name(listing, caplog):
    listing(["other"])

    model_check.check_configured_model(settings())

    (message,) = warnings_of(caplog)
    assert "deepseek-flash" in message and KEY not in caplog.text


@pytest.mark.parametrize(
    "failure", [LLMError("LLM API returned HTTP 401", retryable=False), ValueError("bad url")]
)
def test_an_endpoint_that_cannot_be_asked_only_warns(listing, caplog, failure):
    listing(failure)

    model_check.check_configured_model(settings())

    (message,) = warnings_of(caplog)
    assert "deepseek-flash" in message and KEY not in caplog.text


def test_without_a_key_nothing_is_asked(listing, caplog):
    fake = listing([])

    model_check.check_configured_model(settings(key="  "))

    assert fake.timeouts == [] and warnings_of(caplog) == []
