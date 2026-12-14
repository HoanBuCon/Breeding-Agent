"""Conversation outbox (ADR-017 item 9).

A service that changes something a conversation must hear about publishes an event in the same
transaction as the change. The graph never receives it from outside: the next turn's ``prepare``
node takes the undelivered events and puts them into the history. Callers own the transaction.
"""

from typing import Any

from sqlalchemy import select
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
