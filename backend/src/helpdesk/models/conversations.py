"""Conversations and their trace (ERD 2.6)."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, Index, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from helpdesk.core.model_base import (
    IdMixin,
    empty_json_array,
    empty_json_object,
    fk,
    one_of,
)
from helpdesk.models.base import Base
from helpdesk.models.enums import (
    ConversationEventKind,
    ConversationStatus,
    InvocationDecision,
    InvocationState,
)

__all__ = ["Conversation", "ConversationEvent", "RequesterMessage", "ToolInvocation"]


class Conversation(IdMixin, Base):
    __tablename__ = "conversations"
    __table_args__ = (one_of("status", ConversationStatus),)

    # Also the LangGraph thread_id
    public_id: Mapped[str] = mapped_column(unique=True)
    access_token_hash: Mapped[str]
    source_key: Mapped[str]
    authenticated_employee_id: Mapped[int | None] = fk("employees.id", nullable=True)
    claimed_employee_id: Mapped[int | None] = fk("employees.id", nullable=True)
    verified_employee_id: Mapped[int | None] = fk("employees.id", nullable=True)
    verified_at: Mapped[datetime | None]
    status: Mapped[str]
    agent_config: Mapped[str]
    started_at: Mapped[datetime]
    ended_at: Mapped[datetime | None]
    title: Mapped[str | None]  # given by the person; secrets removed
    pinned_at: Mapped[datetime | None]


class RequesterMessage(IdMixin, Base):
    """Core's copy of what the person typed, secrets removed: the approval and ticket pages, the
    conversation list and the turn limit read it without Agent 67 (FR-SVC-06)."""

    __tablename__ = "requester_messages"
    __table_args__ = (Index("ix_requester_messages_conversation", "conversation_id", "id"),)

    conversation_id: Mapped[int] = fk("conversations.id")
    content: Mapped[str]
    created_at: Mapped[datetime]


class ToolInvocation(IdMixin, Base):
    __tablename__ = "tool_invocations"
    __table_args__ = (
        one_of("state", InvocationState),
        one_of("decision", InvocationDecision),
        CheckConstraint(
            "state = 'started' OR (decision IS NOT NULL AND guard_outcome IS NOT NULL)",
            name="done_has_decision",
        ),
        UniqueConstraint(
            "conversation_id", "tool_call_id", name="uq_tool_invocations_conversation_call"
        ),
        # Business-level idempotency key (ADR-017 item 2)
        Index(
            "uq_tool_invocations_natural_key",
            "natural_key",
            unique=True,
            postgresql_where=text("natural_key IS NOT NULL"),
        ),
        Index("ix_tool_invocations_conversation_tool", "conversation_id", "tool_name"),
    )

    conversation_id: Mapped[int] = fk("conversations.id")
    # NULL for retrievals made inside the doc_qa subgraph, which have no assistant message of
    # their own and point at their consult_documents call through parent_invocation_id.
    message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # Agent 67's row
    tool_call_id: Mapped[str]
    state: Mapped[str]
    natural_key: Mapped[str | None]
    parent_invocation_id: Mapped[int | None] = fk("tool_invocations.id", nullable=True)
    tool_name: Mapped[str]
    arguments: Mapped[Any] = mapped_column(JSONB, server_default=empty_json_object())
    # Both NULL only while state = 'started': the row is inserted before the service decides
    decision: Mapped[str | None]
    guard_outcome: Mapped[str | None]
    rule_ids: Mapped[Any] = mapped_column(JSONB, server_default=empty_json_array())
    shadow_violations: Mapped[Any] = mapped_column(JSONB, server_default=empty_json_array())
    # NULL while state = 'started'; never holds restricted document text (ADR-017 item 11)
    result: Mapped[Any | None] = mapped_column(JSONB, nullable=True)
    latency_ms: Mapped[int | None]
    created_at: Mapped[datetime]


class ConversationEvent(IdMixin, Base):
    """Outbox: written in the same transaction as the business change (ADR-017 item 9)."""

    __tablename__ = "conversation_events"
    __table_args__ = (
        one_of("kind", ConversationEventKind),
        Index(
            "ix_conversation_events_undelivered",
            "conversation_id",
            postgresql_where=text("delivered_at IS NULL"),
        ),
    )

    conversation_id: Mapped[int] = fk("conversations.id")
    kind: Mapped[str]
    payload: Mapped[Any] = mapped_column(JSONB, server_default=empty_json_object())
    created_at: Mapped[datetime]
    delivered_at: Mapped[datetime | None]
