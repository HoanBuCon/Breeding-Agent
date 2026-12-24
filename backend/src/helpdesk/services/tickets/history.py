"""The history of a ticket: one row per event, who did it, and the public facts of a ticket
(FR-TKT-05). Every change of a ticket adds its row here.
"""

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from helpdesk.core.clock import local_iso
from helpdesk.models.enums import STAFF_ROLES, TicketActorType, TicketEventType
from helpdesk.models.itsm import Ticket, TicketEvent
from helpdesk.policy.context import ActionContext
from helpdesk.services import audit

# Marks an event that repeats what was done at the external ticket desk
SOURCE_KEY = "source"
EXTERNAL_SOURCE = "external_desk"


def _actor(ctx: ActionContext) -> tuple[TicketActorType, int | None]:
    if ctx.channel == "agent":
        return TicketActorType.AGENT, None
    if ctx.channel == "system":
        return TicketActorType.SYSTEM, None
    kind = TicketActorType.STAFF if ctx.role in STAFF_ROLES else TicketActorType.EMPLOYEE
    return kind, ctx.actor_employee_id


def ticket_data(ticket: Ticket) -> dict[str, Any]:
    return {
        "ticket_number": ticket.number,
        "status": ticket.status,
        "priority": ticket.priority,
        "assigned_group": ticket.assigned_group,
        "sla_response_due": local_iso(ticket.sla_response_due),
        "sla_resolve_due": local_iso(ticket.sla_resolve_due),
    }


def add_event(
    session: Session,
    ctx: ActionContext,
    ticket: Ticket,
    event_type: TicketEventType,
    now: datetime,
    payload: dict[str, Any] | None = None,
) -> None:
    actor_type, actor_id = _actor(ctx)
    audit.assert_safe_json(payload or {}, "ticket event")
    session.add(
        TicketEvent(
            ticket_id=ticket.id,
            actor_type=actor_type.value,
            actor_id=actor_id,
            event_type=event_type.value,
            payload=payload or {},
            created_at=now,
        )
    )
    session.flush()
