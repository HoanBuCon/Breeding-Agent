"""Agent 67 as a real process runs it: configured LLM, retrieval models, PostgreSQL checkpointer."""

import logging
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace

from agent67.checkpoint import open_checkpointer
from agent67.knowledge.onnx_models import load_retrieval_models
from agent67.llm.openai_compat import OpenAICompatProvider
from agent67.llm.provider import (
    ChatMessage,
    ChatOptions,
    ChatProvider,
    ChatResult,
    LLMError,
)
from agent67.runtime import AgentRuntime, build_runtime, metered_provider
from helpdesk.contract.core_client import CoreClient
from helpdesk.contract.tools import ToolSchema
from helpdesk.core.config import Settings
from helpdesk.core.run_context import RunContext

logger = logging.getLogger(__name__)


class _NoKeyProvider:
    """Stands in when ``LLM_API_KEY`` is empty: every call fails as a non-retryable LLM error,
    so the runtime recovers as it does for an unreachable model (apology and handoff)."""

    def complete(
        self,
        messages: Sequence[ChatMessage],  # noqa: ARG002  # names set by ChatProvider
        tools: Sequence[ToolSchema] = (),  # noqa: ARG002
        options: ChatOptions | None = None,  # noqa: ARG002
    ) -> ChatResult:
        raise LLMError("LLM_API_KEY is empty", retryable=False)


def _configured_provider(settings: Settings) -> ChatProvider:
    if settings.llm_api_key.get_secret_value().strip():
        return OpenAICompatProvider.from_settings(settings)
    logger.warning(
        "LLM_API_KEY is empty: the assistant cannot answer, chat turns are handed to a "
        "technician. Set it in .env and restart."
    )
    return _NoKeyProvider()


@contextmanager
def open_configured_agent(rc: RunContext, core: CoreClient) -> Iterator[AgentRuntime]:
    """An agent that calls the LLM named in the settings (which costs money), with the retrieval
    models the settings ask for; the checkpointer pool closes when the block ends."""
    rc = replace(rc, retrieval_models=load_retrieval_models(rc.settings))
    metered = metered_provider(rc, _configured_provider(rc.settings))
    with open_checkpointer(rc.settings) as checkpointer:
        yield build_runtime(rc, core=core, metered=metered, checkpointer=checkpointer)
