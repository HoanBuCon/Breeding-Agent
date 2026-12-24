"""Startup check of the configured model name (ADR-004 item 4). It only warns."""

import logging

from agent67.llm.openai_compat import OpenAICompatProvider
from helpdesk.core.config import AgentSettings

MODEL_CHECK_TIMEOUT_S = 5.0

logger = logging.getLogger(__name__)


def check_configured_model(settings: AgentSettings) -> None:
    """Ask the endpoint which models it offers and warn when ``LLM_MODEL`` is not among them or
    the question fails. Does nothing without a key. Never raises."""
    if not settings.llm_api_key.get_secret_value().strip():
        return
    try:
        provider = OpenAICompatProvider.from_settings(settings, timeout=MODEL_CHECK_TIMEOUT_S)
        offered = provider.list_models()
    except Exception as error:  # a startup check must not keep the API down
        logger.warning(
            "could not check LLM_MODEL '%s' with the endpoint: %s",
            settings.llm_model,
            type(error).__name__,
        )
        return
    if settings.llm_model not in offered:
        logger.warning(
            "LLM_MODEL '%s' is not offered by the endpoint; chat turns will fail. Offered: %s",
            settings.llm_model,
            ", ".join(sorted(offered)) or "none",
        )
