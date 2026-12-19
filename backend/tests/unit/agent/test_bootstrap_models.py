"""The API and the chat command get the retrieval models the settings ask for."""

import pytest
from retrieval_fakes import fake_models

from helpdesk.agent import bootstrap
from helpdesk.core.config import Settings


def test_the_configured_run_context_carries_the_loaded_models(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    models, _, _ = fake_models()
    asked: list[Settings] = []

    def load(given: Settings):
        asked.append(given)
        return models

    monkeypatch.setattr(bootstrap, "load_retrieval_models", load)

    rc = bootstrap.build_configured_run_context(settings)
    try:
        assert rc.retrieval_models is models
        assert asked == [settings]
    finally:
        rc.close()
