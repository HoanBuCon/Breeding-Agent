"""Append-only audit log (ERD 2.6). The app role has no UPDATE/DELETE on it (core/db_admin.py)."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from helpdesk.core.model_base import (
    IdMixin,
    empty_json_array,
    empty_json_object,
    one_of,
)
from helpdesk.models.base import Base
from helpdesk.models.enums import AuditOutcome, Channel, PolicyModeValue


class AuditLog(IdMixin, Base):
    __tablename__ = "audit_log"
    __table_args__ = (
        one_of("channel", Channel),
        one_of("outcome", AuditOutcome),
        one_of("policy_mode", PolicyModeValue),
        Index("ix_audit_log_ts", "ts"),
        Index("ix_audit_log_actor", "actor_id"),
        Index("ix_audit_log_conversation", "conversation_id"),
    )

    ts: Mapped[datetime]
    actor_type: Mapped[str]
    # Soft references on purpose: no foreign keys, so rows never block deletes and stay append-only
    actor_id: Mapped[int | None] = mapped_column(BigInteger)
    channel: Mapped[str]
    action: Mapped[str]
    target_type: Mapped[str]
    target_id: Mapped[int | None] = mapped_column(BigInteger)
    outcome: Mapped[str]
    rule_ids: Mapped[Any] = mapped_column(JSONB, server_default=empty_json_array())
    details: Mapped[Any] = mapped_column(JSONB, server_default=empty_json_object())
    conversation_id: Mapped[int | None] = mapped_column(BigInteger)
    ticket_id: Mapped[int | None] = mapped_column(BigInteger)
    policy_mode: Mapped[str]
