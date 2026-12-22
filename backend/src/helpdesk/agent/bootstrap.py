"""The agent as a real process runs it: configured LLM, document subgraph, PostgreSQL checkpointer.

Shared by the terminal chat and the API, so that both build the same thing. Tests build their own
runtime over a scripted model instead.
"""

from collections.abc import Iterator
from contextlib import contextmanager

from helpdesk.agent.checkpoint import open_checkpointer
from helpdesk.agent.doc_qa import DocQa, DocQaProviders
from helpdesk.agent.llm.metering import MeteredProvider
from helpdesk.agent.llm.openai_compat import OpenAICompatProvider
from helpdesk.agent.llm.provider import ChatProvider
from helpdesk.agent.runtime import AgentRuntime, build_runtime, metered_provider
from helpdesk.agent.toolset import build_registry
from helpdesk.core.config import Settings
from helpdesk.core.run_context import RunContext, build_run_context
from helpdesk.models.enums import LlmPurpose
from helpdesk.services.knowledge.onnx_models import load_retrieval_models


def build_configured_run_context(
    settings: Settings | None = None, *, database: str | None = None
) -> RunContext:
    """A run context with the retrieval models the settings ask for (loaded once, shared)."""
    settings = settings or Settings()  # pyright: ignore[reportCallIssue]
    return build_run_context(
        settings, database=database, retrieval_models=load_retrieval_models(settings)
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
    metered = metered_provider(rc, OpenAICompatProvider.from_settings(rc.settings))
    doc_qa = build_doc_qa(metered, rc)
    with open_checkpointer(rc.settings) as checkpointer:
        yield build_runtime(
            rc, metered=metered, registry=build_registry(doc_qa), checkpointer=checkpointer
        )
