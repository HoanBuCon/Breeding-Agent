"""Contexts, drafts and lookups shared by the ticket tests."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.models.enums import Impact, TicketCategory, TicketType, Urgency
from helpdesk.models.itsm import Ticket, TicketEvent
from helpdesk.policy.context import ActionContext
from helpdesk.services.tickets.filing import TicketDraft


def agent_ctx(conversation_id: int | None = 1, **kw: Any) -> ActionContext:
    values: dict[str, Any] = {
        "channel": "agent",
        "conversation_id": conversation_id,
        "source_key": "source-1",
        **kw,
    }
    return ActionContext(**values)


def verified_ctx(employee_id: int, conversation_id: int | None = 1, **kw: Any) -> ActionContext:
    return agent_ctx(
        conversation_id,
        verified_employee_id=employee_id,
        identity_level="verified",
        **kw,
    )


def logged_in_ctx(employee_id: int, conversation_id: int | None = 1, **kw: Any) -> ActionContext:
    return agent_ctx(
        conversation_id,
        authenticated_employee_id=employee_id,
        identity_level="authenticated",
        **kw,
    )


def incident_draft(**kw: Any) -> TicketDraft:
    values: dict[str, Any] = {
        "type": TicketType.INCIDENT,
        "service_code": "SV-12",
        "category": TicketCategory.NETWORK,
        "subcategory": "wifi",
        "subject": "Wi-Fi chập chờn",
        "description": "Mất kết nối liên tục ở tầng 3.",
        "impact": Impact.SINGLE_BLOCKED,
        "urgency": Urgency.HIGH,
        **kw,
    }
    return TicketDraft(**values)


def inquiry_draft(**kw: Any) -> TicketDraft:
    values: dict[str, Any] = {
        "type": TicketType.INQUIRY,
        "service_code": "SV-13",
        "category": TicketCategory.OTHER,
        "subcategory": "other",
        "subject": "Hỏi quy định",
        "description": "Quy định làm việc từ xa?",
        **kw,
    }
    return TicketDraft(**values)


def all_tickets(session: Session) -> list[Ticket]:
    return list(session.scalars(select(Ticket).order_by(Ticket.id)))


def events_of(session: Session, ticket: Ticket, event_type: str | None = None) -> list[TicketEvent]:
    query = select(TicketEvent).where(TicketEvent.ticket_id == ticket.id).order_by(TicketEvent.id)
    if event_type is not None:
        query = query.where(TicketEvent.event_type == event_type)
    return list(session.scalars(query))
