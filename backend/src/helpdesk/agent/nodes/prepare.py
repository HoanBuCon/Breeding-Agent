"""Node ``prepare``: start of a turn."""

import json
from typing import Any

from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage
from langgraph.runtime import Runtime
from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.agent.nodes.common import database_text
from helpdesk.agent.spotlight import system_event
from helpdesk.agent.state import AgentState
from helpdesk.core.run_context import RunContext
from helpdesk.models.conversations import Conversation
from helpdesk.models.enums import MessageRole
from helpdesk.services.conversation import events, trace
from helpdesk.services.identity.secret_filter import redact_secrets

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


def _session_notice(session: Session, conversation_id: int) -> SystemMessage:
    """Whether the user is logged in, never who they are: no identity goes into the state."""
    logged_in = session.scalar(
        select(Conversation.authenticated_employee_id.is_not(None)).where(
            Conversation.id == conversation_id
        )
    )
    text = _LOGGED_IN_TEXT if logged_in else _ANONYMOUS_TEXT
    return SystemMessage(system_event(SESSION_EVENT_KIND, text))


def prepare(state: AgentState, runtime: Runtime[RunContext]) -> dict[str, Any]:
    """Reset the turn counters, check the new user message for secrets once more (the API
    already did: a second layer), tell the model once whether the user is logged in, and turn
    undelivered outbox events into history messages.

    The events are marked delivered in the same transaction that stores their copy in
    ``messages``. A process crash between that commit and the checkpoint loses the notice for
    the model; the copy in ``messages`` and the portal still show it.
    """
    rc = runtime.context
    conversation_id = state["conversation_id"]
    new_messages: list[AnyMessage] = []
    with rc.session_factory() as session:
        user_message = _last_user_message(state["messages"])
        if user_message is not None:
            redaction = redact_secrets(
                session,
                conversation_id,
                str(user_message.content),
                clock=rc.clock,
                secret=rc.settings.app_secret_key.get_secret_value(),
            )
            if redaction.redacted:
                new_messages.append(HumanMessage(redaction.text, id=user_message.id))
        if len(state["messages"]) == 1:
            new_messages.append(_session_notice(session, conversation_id))
        for event in events.take_undelivered(session, rc.clock, conversation_id):
            body = system_event(
                event.kind, json.dumps(events.payload_for_agent(event.payload), ensure_ascii=False)
            )
            trace.add_message(
                session,
                rc.clock,
                conversation_id,
                role=MessageRole.SYSTEM_EVENT,
                content=database_text(body),
            )
            new_messages.append(SystemMessage(body, id=f"event-{event.id}"))
        session.commit()
    return {**TURN_RESET, "messages": new_messages}
