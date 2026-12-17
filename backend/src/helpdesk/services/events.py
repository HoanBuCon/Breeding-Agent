"""Conversation outbox (ADR-017 item 9).

A service that changes something a conversation must hear about publishes an event in the same
transaction as the change. The graph never receives it from outside: the next turn's ``prepare``
node takes the undelivered events and puts them into the history. Callers own the transaction.
"""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.models.conversations import ConversationEvent
from helpdesk.models.enums import ConversationEventKind
from helpdesk.services.audit import assert_safe_json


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


def take_undelivered(
    session: Session, clock: Clock, conversation_id: int
) -> list[ConversationEvent]:
    """Events not reported yet, oldest first, marked delivered now. The row lock makes a second
    reader wait instead of reporting the same event twice."""
    rows = list(
        session.scalars(
            select(ConversationEvent)
            .where(
                ConversationEvent.conversation_id == conversation_id,
                ConversationEvent.delivered_at.is_(None),
            )
            .order_by(ConversationEvent.id)
            .with_for_update()
        )
    )
    now = clock.now()
    for row in rows:
        row.delivered_at = now
    session.flush()
    return rows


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
