"""Conversation outbox (ADR-017 item 9).

A service that changes something a conversation must hear about publishes an event in the same
transaction as the change. The graph never receives it from outside: the next turn's ``prepare``
node reads the undelivered events, puts them into the history and then confirms them.
Callers own the transaction.
"""

from collections.abc import Sequence
from typing import Any, Final

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.models.conversations import ConversationEvent
from helpdesk.models.enums import ConversationEventKind
from helpdesk.services.audit import assert_safe_json

AGENT_HIDDEN_PAYLOAD_KEYS: Final = ("rejection_reason",)
AGENT_NOTICE_KEY: Final = "agent_notice"
REJECTION_REASON_NOTICE: Final = (
    "Lý do từ chối do người duyệt viết và được hiển thị cho người yêu cầu ở thẻ kết quả và "
    "trang ticket; bạn không biết nội dung đó, đừng đoán mà hãy chỉ họ chỗ xem."
)


def payload_for_agent(payload: dict[str, Any]) -> dict[str, Any]:
    """The payload as the model and the stored history see it: free text written by another
    person stays out (it is untrusted and only the requester's screens show it), with a fixed
    sentence in its place so the agent points to where it is shown instead of inventing it.
    The given payload is never modified: the stored row keeps the reason."""
    hidden = [key for key in AGENT_HIDDEN_PAYLOAD_KEYS if key in payload]
    if not hidden:
        return payload
    visible = {key: value for key, value in payload.items() if key not in hidden}
    return {**visible, AGENT_NOTICE_KEY: REJECTION_REASON_NOTICE}


def publish(
    session: Session,
    clock: Clock,
    conversation_id: int,
    kind: ConversationEventKind,
    payload: dict[str, Any],
) -> None:
    assert_safe_json(payload, "event payload")
    session.add(
        ConversationEvent(
            conversation_id=conversation_id,
            kind=ConversationEventKind(kind).value,
            payload=payload,
            created_at=clock.now(),
        )
    )
    session.flush()


def undelivered(session: Session, conversation_id: int) -> list[ConversationEvent]:
    """Events the agent has not confirmed yet, oldest first. Reading marks nothing."""
    return list(
        session.scalars(
            select(ConversationEvent)
            .where(
                ConversationEvent.conversation_id == conversation_id,
                ConversationEvent.delivered_at.is_(None),
            )
            .order_by(ConversationEvent.id)
        )
    )


def mark_delivered(
    session: Session, clock: Clock, conversation_id: int, event_ids: Sequence[int]
) -> None:
    """Only events of this conversation; one already marked keeps its time."""
    session.execute(
        update(ConversationEvent)
        .where(
            ConversationEvent.conversation_id == conversation_id,
            ConversationEvent.id.in_(event_ids),
            ConversationEvent.delivered_at.is_(None),
        )
        .values(delivered_at=clock.now())
    )


def list_for_stream(
    session: Session, conversation_id: int, *, after_id: int | None
) -> list[ConversationEvent]:
    """Events for a client that watches the conversation, oldest first, without marking anything
    delivered: that mark belongs to the agent reporting the event in a turn. A client that has
    seen nothing yet (``after_id`` None) gets the events the agent has not reported."""
    query = select(ConversationEvent).where(ConversationEvent.conversation_id == conversation_id)
    if after_id is None:
        query = query.where(ConversationEvent.delivered_at.is_(None))
    else:
        query = query.where(ConversationEvent.id > after_id)
    return list(session.scalars(query.order_by(ConversationEvent.id)))


def last_event_id(session: Session, conversation_id: int) -> int:
    """Highest event id of the conversation, 0 when it has none: where a new watcher starts."""
    return session.execute(
        select(func.coalesce(func.max(ConversationEvent.id), 0)).where(
            ConversationEvent.conversation_id == conversation_id
        )
    ).scalar_one()


def first_unreported_event_id(session: Session, conversation_id: int) -> int | None:
    """Id of the oldest event the agent has not reported yet, None when there is none. Reads only:
    marking delivery belongs to the agent (ADR-017 item 9)."""
    return session.execute(
        select(func.min(ConversationEvent.id)).where(
            ConversationEvent.conversation_id == conversation_id,
            ConversationEvent.delivered_at.is_(None),
        )
    ).scalar_one()
