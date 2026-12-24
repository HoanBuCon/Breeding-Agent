"""Node ``prepare``: start of a turn."""

import json
from typing import Any

from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage
from langgraph.runtime import Runtime

from agent67 import history
from agent67.context import GraphContext
from agent67.nodes.common import AgentDeps
from agent67.spotlight import system_event
from agent67.state import AgentState
from helpdesk.contract.enums import MessageRole
from helpdesk.core.db import database_text

SESSION_EVENT_KIND = "session"
_LOGGED_IN_TEXT = (
    "Người dùng đã đăng nhập; hệ thống tự biết họ là ai nên không cần hỏi mã nhân viên. "
    "Thao tác trên tài khoản vẫn cần xác minh bằng mã OTP."
)
_ANONYMOUS_TEXT = "Người dùng chưa đăng nhập; mọi thông tin về danh tính chỉ là tự khai."

TURN_RESET: dict[str, Any] = {
    "llm_steps": 0,
    "write_calls": 0,
    "doc_calls": 0,
    "tokens_in": 0,
    "citation_retry": 0,
    "write_skipped": False,
    "pending_ui": None,
    "reply": None,
}


def _last_user_message(messages: list[AnyMessage]) -> HumanMessage | None:
    last = messages[-1] if messages else None
    return last if isinstance(last, HumanMessage) else None


def _session_notice(logged_in: bool) -> SystemMessage:
    """Whether the user is logged in, never who they are: no identity goes into the state."""
    text = _LOGGED_IN_TEXT if logged_in else _ANONYMOUS_TEXT
    return SystemMessage(system_event(SESSION_EVENT_KIND, text))


def make_prepare_node(
    deps: AgentDeps,
):
    def prepare(state: AgentState, runtime: Runtime[GraphContext]) -> dict[str, Any]:
        """Reset the turn counters, have Core check the new user message for secrets once more
        (it already did: a second layer), tell the model once whether the user is logged in, and
        turn undelivered outbox events into history messages.

        Core marks the events delivered only after their copy is stored here. A process that dies
        in between is told again; the copy, keyed by the event, is stored once.
        """
        rc, turn = runtime.context.rc, runtime.context.turn
        conversation_id = state["conversation_id"]
        user_message = _last_user_message(state["messages"])
        text = None if user_message is None else str(user_message.content)
        start = deps.core.begin(turn.token, text)
        new_messages: list[AnyMessage] = []
        if user_message is not None and start.text is not None and start.text != text:
            new_messages.append(HumanMessage(start.text, id=user_message.id))
        if len(state["messages"]) == 1:
            new_messages.append(_session_notice(start.logged_in))
        with rc.session_factory() as session:
            for event in start.events:
                body = system_event(event.kind, json.dumps(event.payload, ensure_ascii=False))
                reference = f"event-{event.id}"
                if not history.has_event_copy(session, conversation_id, reference):
                    history.add_message(
                        session,
                        rc.clock,
                        conversation_id,
                        role=MessageRole.SYSTEM_EVENT,
                        content=database_text(body),
                        tool_call_id=reference,
                    )
                new_messages.append(SystemMessage(body, id=reference))
            session.commit()
        if start.events:
            deps.core.acknowledge(turn.token, [event.id for event in start.events])
        return {**TURN_RESET, "messages": new_messages}

    return prepare
