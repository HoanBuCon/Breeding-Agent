"""The agent as a real process runs it: configured LLM, document subgraph, PostgreSQL checkpointer.

Shared by the terminal chat and the API, so that both build the same thing. Tests build their own
runtime over a scripted model instead.
"""

import logging
from collections.abc import Iterator, Sequence
from contextlib import contextmanager

from helpdesk.agent.checkpoint import open_checkpointer
from helpdesk.agent.doc_qa import DocQa, DocQaProviders
from helpdesk.agent.llm.metering import MeteredProvider
from helpdesk.agent.llm.openai_compat import OpenAICompatProvider
from helpdesk.agent.llm.provider import (
    ChatMessage,
    ChatOptions,
    ChatProvider,
    ChatResult,
    LLMError,
    ToolSchema,
)
from helpdesk.agent.runtime import AgentRuntime, build_runtime, metered_provider
from helpdesk.agent.toolset import build_registry
from helpdesk.core.config import IdentityProvider, Settings
from helpdesk.core.directory import DirectoryAdapter
from helpdesk.core.run_context import RunContext, build_run_context
from helpdesk.models.enums import LlmPurpose
from helpdesk.preflight import NotReadyError
from helpdesk.services.knowledge.onnx_models import load_retrieval_models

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


def build_configured_run_context(
    settings: Settings | None = None,
    *,
    database: str | None = None,
    directory: DirectoryAdapter | None = None,
) -> RunContext:
    """A run context with the retrieval models the settings ask for (loaded once, shared).
    ``directory`` must be given when the settings select an external account system."""
    settings = settings or Settings()  # pyright: ignore[reportCallIssue]
    if settings.identity_provider is not IdentityProvider.SIMULATED and directory is None:
        # Without the adapter, changes would be made on the copy in this database only.
        raise NotReadyError(
            f"IDENTITY_PROVIDER={settings.identity_provider}: tiến trình này không được dựng kèm "
            "adapter. Chạy API bằng helpdesk.server:app."
        )
    return build_run_context(
        settings,
        database=database,
        retrieval_models=load_retrieval_models(settings),
        directory=directory,
    )


def build_doc_qa(metered: MeteredProvider, rc: RunContext) -> DocQa:
    """The document subgraph with each LLM step metered under its own purpose and node name."""

    def tagged(purpose: LlmPurpose, graph_node: str) -> ChatProvider:
        return metered.bind(purpose=purpose, conversation_id=None, graph_node=graph_node)

    providers = DocQaProviders(
        decompose=tagged(LlmPurpose.DOC_QA_DECOMPOSE, "doc_qa.decompose"),
        rewrite=tagged(LlmPurpose.DOC_QA_REWRITE, "doc_qa.rewrite"),
        generate=tagged(LlmPurpose.DOC_QA_GENERATE, "doc_qa"),
    )
    return DocQa(providers, rc)


@contextmanager
def open_configured_runtime(rc: RunContext) -> Iterator[AgentRuntime]:
    """A runtime that calls the LLM named in the settings (which costs money); the checkpointer
    pool closes when the block ends."""
    metered = metered_provider(rc, _configured_provider(rc.settings))
    doc_qa = build_doc_qa(metered, rc)
    with open_checkpointer(rc.settings) as checkpointer:
        yield build_runtime(
            rc, metered=metered, registry=build_registry(doc_qa), checkpointer=checkpointer
        )
