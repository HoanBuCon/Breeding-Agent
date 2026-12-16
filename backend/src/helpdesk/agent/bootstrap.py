"""The agent as a real process runs it: configured LLM, document subgraph, PostgreSQL checkpointer.

Shared by the terminal chat and the API, so that both build the same thing. Tests build their own
runtime over a scripted model instead.
"""

from collections.abc import Iterator
from contextlib import contextmanager

from helpdesk.agent.checkpoint import open_checkpointer
from helpdesk.agent.doc_qa import DocQa
from helpdesk.agent.llm.openai_compat import OpenAICompatProvider
from helpdesk.agent.runtime import AgentRuntime, build_runtime, metered_provider
from helpdesk.agent.toolset import build_registry
from helpdesk.core.run_context import RunContext
from helpdesk.models.enums import LlmPurpose


@contextmanager
def open_configured_runtime(rc: RunContext) -> Iterator[AgentRuntime]:
    """A runtime that calls the LLM named in the settings (which costs money); the checkpointer
    pool closes when the block ends."""
    metered = metered_provider(rc, OpenAICompatProvider.from_settings(rc.settings))
    doc_qa = DocQa(
        metered.bind(purpose=LlmPurpose.DOC_QA_GENERATE, conversation_id=None, graph_node="doc_qa"),
        rc,
    )
    with open_checkpointer(rc.settings) as checkpointer:
        yield build_runtime(
            rc, metered=metered, registry=build_registry(doc_qa), checkpointer=checkpointer
        )
