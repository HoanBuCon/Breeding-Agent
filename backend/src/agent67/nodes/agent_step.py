"""Node ``agent``: one LLM step."""

from typing import Any

from langchain_core.messages import AIMessage
from langgraph.runtime import Runtime
from langgraph.types import RetryPolicy

from agent67 import history
from agent67.context import GraphContext
from agent67.llm.convert import (
    from_chat_message,
    missing_tool_results,
    to_chat_message,
    to_chat_messages,
)
from agent67.llm.provider import ChatMessage, ChatOptions, LLMError
from agent67.models.enums import LlmPurpose
from agent67.nodes.common import DB_MESSAGE_ID, AgentDeps
from agent67.state import AgentState
from helpdesk.contract.enums import MessageRole
from helpdesk.core.db import database_text
from helpdesk.core.run_context import AgentRunContext

AGENT_TEMPERATURE = 0.0  # section 7: 0.0 to 0.3 for the agent
RETRY_ATTEMPTS = 3  # NFR-REL-02; counts the first try
RETRY_FIRST_INTERVAL_S = 1.0


class OpenToolCallsError(AssertionError):
    """A tool call without a result reached the LLM: a bug, never a runtime condition."""


def llm_retry_policy(initial_interval: float = RETRY_FIRST_INTERVAL_S) -> RetryPolicy:
    # The library default retries every exception, 400 and 401 included.
    return RetryPolicy(
        max_attempts=RETRY_ATTEMPTS,
        initial_interval=initial_interval,
        retry_on=lambda exc: isinstance(exc, LLMError) and exc.retryable,
    )


def _store_assistant_message(rc: AgentRunContext, conversation_id: int, reply: AIMessage) -> int:
    chat = to_chat_message(reply)
    calls = [{"id": c.id, "name": c.name, "arguments": c.arguments} for c in chat.tool_calls]
    with rc.session_factory() as session:
        row = history.add_message(
            session,
            rc.clock,
            conversation_id,
            role=MessageRole.ASSISTANT,
            content=database_text(chat.content),
            tool_calls=[{k: database_text(v) for k, v in call.items()} for call in calls],
        )
        session.commit()
        return row.id


def make_agent_node(
    deps: AgentDeps,
):
    def agent(state: AgentState, runtime: Runtime[GraphContext]) -> dict[str, Any]:
        rc = runtime.context.rc
        conversation_id = state["conversation_id"]
        past = state["messages"]
        open_calls = missing_tool_results(past)
        if open_calls:
            ids = ", ".join(call.id for call in open_calls)
            raise OpenToolCallsError(f"tool calls without a result before an LLM call: {ids}")

        provider = deps.provider.bind(
            purpose=LlmPurpose.AGENT, conversation_id=conversation_id, graph_node="agent"
        )
        result = provider.complete(
            [ChatMessage("system", deps.prompt.text), *to_chat_messages(past)],
            [info.schema for info in deps.tools],
            ChatOptions(temperature=AGENT_TEMPERATURE),
        )
        reply = from_chat_message(result.message)
        if isinstance(reply, AIMessage) and result.message.tool_calls:
            # A call is stored under this row's id (ADR-017 layer 1), so a text-only answer
            # waits for ``finalize`` and is stored once, in its displayed form.
            message_id = _store_assistant_message(rc, conversation_id, reply)
            reply.additional_kwargs[DB_MESSAGE_ID] = message_id
        return {
            "messages": [reply],
            "llm_steps": state.get("llm_steps", 0) + 1,
            "tokens_in": state.get("tokens_in", 0) + result.usage.prompt_tokens,
        }

    return agent
