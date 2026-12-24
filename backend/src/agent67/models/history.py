"""The message history and the model calls of each conversation (ERD 2.6)."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, Integer, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, REAL
from sqlalchemy.orm import Mapped, mapped_column

from agent67.models.base import Base
from agent67.models.enums import LlmPurpose
from helpdesk.contract.enums import MessageRole
from helpdesk.core.model_base import IdMixin, false_default, one_of, zero_default


class Message(IdMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (
        one_of("role", MessageRole),
        UniqueConstraint("conversation_id", "seq", name="uq_messages_conversation_seq"),
    )

    conversation_id: Mapped[int] = mapped_column(BigInteger)  # Core's conversation
    seq: Mapped[int]
    role: Mapped[str]
    content: Mapped[str]
    tool_calls: Mapped[Any | None] = mapped_column(JSONB, nullable=True)
    tool_call_id: Mapped[str | None]
    created_at: Mapped[datetime]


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

    conversation_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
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
