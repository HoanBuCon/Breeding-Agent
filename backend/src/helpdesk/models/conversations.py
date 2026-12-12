"""Conversations and their trace (ERD 2.6)."""

from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, Index, Integer, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, REAL
from sqlalchemy.orm import Mapped, mapped_column

from helpdesk.models.base import (
    Base,
    IdMixin,
    empty_json_array,
    empty_json_object,
    false_default,
    fk,
    one_of,
    zero_default,
)
from helpdesk.models.enums import (
    ConversationEventKind,
    ConversationStatus,
    InvocationDecision,
    InvocationState,
    LlmPurpose,
    MessageRole,
)

__all__ = ["Conversation", "ConversationEvent", "LlmCall", "Message", "ToolInvocation"]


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


class Message(IdMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (
        one_of("role", MessageRole),
        UniqueConstraint("conversation_id", "seq", name="uq_messages_conversation_seq"),
    )

    conversation_id: Mapped[int] = fk("conversations.id")
    seq: Mapped[int]
    role: Mapped[str]
    content: Mapped[str]
    tool_calls: Mapped[Any | None] = mapped_column(JSONB, nullable=True)
    tool_call_id: Mapped[str | None]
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
    message_id: Mapped[int | None] = fk("messages.id", nullable=True)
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


class LlmCall(IdMixin, Base):
    __tablename__ = "llm_calls"
    __table_args__ = (
        one_of("purpose", LlmPurpose),
        CheckConstraint(
            "prompt_tokens >= 0 AND cache_hit_tokens >= 0 AND cache_miss_tokens >= 0"
            " AND completion_tokens >= 0",
            name="tokens_non_negative",
        ),
    )

    conversation_id: Mapped[int | None] = fk("conversations.id", nullable=True)
    purpose: Mapped[str]
    graph_node: Mapped[str | None]
    model: Mapped[str]
    thinking: Mapped[bool] = mapped_column(server_default=false_default())
    prompt_tokens: Mapped[int] = mapped_column(Integer, server_default=zero_default())
    cache_hit_tokens: Mapped[int] = mapped_column(Integer, server_default=zero_default())
    cache_miss_tokens: Mapped[int] = mapped_column(Integer, server_default=zero_default())
    completion_tokens: Mapped[int] = mapped_column(Integer, server_default=zero_default())
    # NULL = the model has no configured price; must not be read as "free" by the budget check
    cost_usd: Mapped[float | None] = mapped_column(REAL)
    latency_ms: Mapped[int] = mapped_column(Integer, server_default=zero_default())
    finish_reason: Mapped[str | None]
    error: Mapped[str | None]
    created_at: Mapped[datetime]
