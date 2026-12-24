"""Tickets, their history and approvals (ERD 2.4)."""

from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, Index, Integer, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from helpdesk.core.model_base import (
    IdMixin,
    empty_json_object,
    false_default,
    fk,
    one_of,
    zero_default,
)
from helpdesk.models.base import Base
from helpdesk.models.enums import (
    SLA_PAUSED_STATUSES,
    TERMINAL_TICKET_STATUSES,
    ApprovalActionType,
    ApprovalStatus,
    AssignedGroup,
    Channel,
    Impact,
    Priority,
    RequesterVerification,
    TicketActorType,
    TicketCategory,
    TicketEventType,
    TicketStatus,
    TicketType,
    Urgency,
)


def _sql_list(values: tuple[TicketStatus, ...]) -> str:
    return ", ".join(f"'{v.value}'" for v in values)


_PAUSED = _sql_list(SLA_PAUSED_STATUSES)
_ENDED = _sql_list(TERMINAL_TICKET_STATUSES)


class Ticket(IdMixin, Base):
    __tablename__ = "tickets"
    __table_args__ = (
        one_of("type", TicketType),
        one_of("category", TicketCategory),
        one_of("requester_verification", RequesterVerification),
        one_of("impact", Impact),
        one_of("urgency", Urgency),
        one_of("priority", Priority),
        one_of("status", TicketStatus),
        one_of("assigned_group", AssignedGroup),
        one_of("channel", Channel),
        CheckConstraint(
            "type <> 'incident' OR (impact IS NOT NULL AND urgency IS NOT NULL)",
            name="incident_needs_impact_urgency",
        ),
        # Invariant 10: paused exactly while waiting for the user or an approval
        CheckConstraint(
            f"(sla_paused_since IS NOT NULL) = (status IN ({_PAUSED}))",
            name="sla_paused_matches_status",
        ),
        CheckConstraint(
            "sla_paused_seconds >= 0 AND reopen_count >= 0", name="counters_non_negative"
        ),
        Index("ix_tickets_queue", "status", "priority", "assigned_group"),
        Index("ix_tickets_requester_created", "requester_id", "created_at"),
        Index("ix_tickets_parent", "parent_ticket_id"),
        # Natural idempotency key of tickets opened through the deduplicating path (ADR-017 item 2).
        # Tickets that own a request (catalogue, approval) keep intake_key NULL and stay outside.
        Index(
            "uq_tickets_open_intake_key",
            "conversation_id",
            "intake_key",
            unique=True,
            postgresql_where=text(f"intake_key IS NOT NULL AND status NOT IN ({_ENDED})"),
        ),
    )

    number: Mapped[str] = mapped_column(unique=True)
    type: Mapped[str]
    service_code: Mapped[str | None]
    # service_code of a deduplicated ticket (agent channel, one open per conversation and service);
    # NULL when the ticket owns a request or is never deduplicated.
    intake_key: Mapped[str | None]
    category: Mapped[str]
    # Validity of the (category, subcategory) pair is enforced by the ticket service (SRS 3.2.1).
    subcategory: Mapped[str]
    requester_id: Mapped[int | None] = fk("employees.id", nullable=True)
    # Written by the server only; shown apart from AI-written text (ADR-017 item 7)
    requester_verification: Mapped[str]
    affected_employee_id: Mapped[int | None] = fk("employees.id", nullable=True)
    subject: Mapped[str]
    description: Mapped[str]
    agent_summary: Mapped[str | None]
    impact: Mapped[str | None]
    urgency: Mapped[str | None]
    priority: Mapped[str]
    priority_confirmed: Mapped[bool] = mapped_column(server_default=false_default())
    status: Mapped[str]
    escalated: Mapped[bool] = mapped_column(server_default=false_default())
    parent_ticket_id: Mapped[int | None] = fk("tickets.id", nullable=True)
    sla_breached: Mapped[bool] = mapped_column(server_default=false_default())
    assigned_group: Mapped[str]
    assignee_id: Mapped[int | None] = fk("employees.id", nullable=True)
    channel: Mapped[str]
    conversation_id: Mapped[int | None] = fk("conversations.id", nullable=True)
    sla_response_due: Mapped[datetime]
    sla_resolve_due: Mapped[datetime]
    sla_paused_since: Mapped[datetime | None]
    sla_paused_seconds: Mapped[int] = mapped_column(Integer, server_default=zero_default())
    reopen_count: Mapped[int] = mapped_column(Integer, server_default=zero_default())
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]
    resolved_at: Mapped[datetime | None]
    closed_at: Mapped[datetime | None]


class TicketEvent(IdMixin, Base):
    __tablename__ = "ticket_events"
    __table_args__ = (
        one_of("actor_type", TicketActorType),
        one_of("event_type", TicketEventType),
        Index("ix_ticket_events_ticket_created", "ticket_id", "created_at"),
    )

    ticket_id: Mapped[int] = fk("tickets.id")
    actor_type: Mapped[str]
    actor_id: Mapped[int | None] = fk("employees.id", nullable=True)
    event_type: Mapped[str]
    payload: Mapped[Any] = mapped_column(JSONB, server_default=empty_json_object())
    created_at: Mapped[datetime]


class ApprovalRequest(IdMixin, Base):
    __tablename__ = "approval_requests"
    __table_args__ = (
        one_of("action_type", ApprovalActionType),
        one_of("status", ApprovalStatus),
        CheckConstraint("requester_id <> approver_id", name="requester_not_approver"),
        Index("ix_approval_requests_approver_status", "approver_id", "status"),
        # Same action for the same beneficiary cannot be pending twice (BR-09)
        Index(
            "uq_approval_requests_live_action_hash",
            "action_hash",
            unique=True,
            postgresql_where=text("status IN ('pending', 'approved')"),
        ),
    )

    number: Mapped[str] = mapped_column(unique=True)
    ticket_id: Mapped[int] = fk("tickets.id")
    requester_id: Mapped[int] = fk("employees.id")
    approver_id: Mapped[int] = fk("employees.id")
    catalog_request_id: Mapped[int | None] = fk("catalog_requests.id", nullable=True)
    action_type: Mapped[str]
    # Must contain the beneficiary (ERD 2.4); schema depends on action_type
    action_params: Mapped[Any] = mapped_column(JSONB)
    action_hash: Mapped[str]
    justification: Mapped[str]
    status: Mapped[str]
    decision_note: Mapped[str | None]
    expires_at: Mapped[datetime]
    decided_at: Mapped[datetime | None]
    executed_at: Mapped[datetime | None]
    created_at: Mapped[datetime]
