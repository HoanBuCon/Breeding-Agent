"""What the graph nodes share: dependencies, progress events, and closing open tool calls."""

from dataclasses import dataclass
from typing import Any

from langchain_core.messages import AIMessage, AnyMessage, ToolMessage
from langgraph.config import get_stream_writer
from sqlalchemy.orm import Session

from agent67 import history
from agent67.doc_qa import DocQa
from agent67.llm.convert import to_chat_message
from agent67.llm.metering import MeteredProvider
from agent67.prompts import SystemPrompt
from agent67.spotlight import wrap_untrusted
from helpdesk.contract.core_client import AskedCall, CoreClient
from helpdesk.contract.enums import MessageRole
from helpdesk.contract.results import skipped_result
from helpdesk.contract.tools import ToolInfo
from helpdesk.core.clock import Clock
from helpdesk.core.db import database_text

DB_MESSAGE_ID = "db_message_id"  # key in AIMessage.additional_kwargs: the stored assistant row


@dataclass(frozen=True, slots=True)
class AgentDeps:
    provider: MeteredProvider
    core: CoreClient
    tools: tuple[ToolInfo, ...]  # Core's catalogue, in the order the model sees it
    doc_qa: DocQa
    prompt: SystemPrompt

    def tool(self, name: str) -> ToolInfo | None:
        return next((info for info in self.tools if info.schema.name == name), None)


def emit_event(event: dict[str, Any]) -> None:
    """A progress event for the conversation's stream; a no-op when nobody listens."""
    get_stream_writer()(event)


def tool_message(tool_call_id: str, tool_name: str, text: str) -> ToolMessage:
    return ToolMessage(wrap_untrusted(f"tool:{tool_name}", text), tool_call_id=tool_call_id)


def store_tool_message(
    session: Session,
    clock: Clock,
    conversation_id: int,
    assistant_message_id: int,
    message: ToolMessage,
) -> None:
    """Write the displayed copy of a tool answer unless an earlier run of the node did."""
    if history.has_tool_message_after(
        session, conversation_id, assistant_message_id, message.tool_call_id
    ):
        return
    history.add_message(
        session,
        clock,
        conversation_id,
        role=MessageRole.TOOL,
        content=database_text(str(message.content)),
        tool_call_id=message.tool_call_id,
    )


def _last_assistant_with_calls(messages: list[AnyMessage]) -> tuple[int, AIMessage] | None:
    for index in range(len(messages) - 1, -1, -1):
        message = messages[index]
        if isinstance(message, AIMessage) and to_chat_message(message).tool_calls:
            return index, message
    return None


def close_open_tool_calls(
    session: Session,
    clock: Clock,
    core: CoreClient,
    token: str,
    conversation_id: int,
    messages: list[AnyMessage],
    reason: str,
) -> list[ToolMessage]:
    """Answers for the tool calls of the last assistant message that have none, so that the
    history never holds a call without a result (ADR-017 item 3).

    A call that did run before the turn died gets the result Core recorded; calling it
    ``skipped`` would make the model repeat or deny something that happened.
    """
    found = _last_assistant_with_calls(messages)
    if found is None:
        return []
    last_index, assistant = found
    answered = {m.tool_call_id for m in messages[last_index + 1 :] if isinstance(m, ToolMessage)}
    message_id = assistant.additional_kwargs.get(DB_MESSAGE_ID)
    open_calls = [c for c in to_chat_message(assistant).tool_calls if c.id not in answered]
    recorded = [None] * len(open_calls)
    if isinstance(message_id, int) and open_calls:
        recorded = core.recorded_results(token, [AskedCall(message_id, c) for c in open_calls])
    closing: list[ToolMessage] = []
    for call, ran in zip(open_calls, recorded, strict=True):
        result = ran or skipped_result(call, reason)
        closing.append(tool_message(call.id, result.tool_name, result.text))
    if isinstance(message_id, int):
        for message in closing:
            store_tool_message(session, clock, conversation_id, message_id, message)
    return closing
