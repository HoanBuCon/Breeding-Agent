"""What of a ticket may leave the system (INTEGRATION_SRS 3.5): nothing is read here beyond what
``OutboundTicket`` and ``OutboundNote`` hold, apart from what decides the kind of a note. The only
free text of an event that leaves is the requester's reply."""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from helpdesk.core.integrations import NoteKind, OutboundNote, OutboundTicket, Requester
from helpdesk.models.enums import TicketActorType, TicketEventType, TicketStatus
from helpdesk.models.itsm import ApprovalRequest, Ticket, TicketEvent
from helpdesk.models.org import Account, Employee
from helpdesk.services.integration import records
from helpdesk.services.requests.approvals import WITHDRAWN_NOTE

_NOTED_EVENTS = (
    TicketEventType.CREATED.value,
    TicketEventType.STATUS_CHANGED.value,
    TicketEventType.REQUESTER_REPLY.value,
)


@dataclass(frozen=True)
class Outbound:
    """``last_event_id`` is the newest event this view of the ticket is known to contain."""

    ticket: OutboundTicket
    notes: tuple[OutboundNote, ...]
    last_event_id: int


def read_outbound(session: Session, ticket_id: int) -> Outbound:
    # The events are read before the ticket, so that a change committed in between leaves a
    # newer event behind and the ticket is looked at again.
    last_event_id = session.execute(
        select(func.coalesce(func.max(TicketEvent.id), 0)).where(TicketEvent.ticket_id == ticket_id)
    ).scalar_one()
    events = session.scalars(
        select(TicketEvent)
        .where(
            TicketEvent.ticket_id == ticket_id,
            TicketEvent.id <= last_event_id,
            TicketEvent.event_type.in_(_NOTED_EVENTS),
        )
        .order_by(TicketEvent.id)
    ).all()
    ticket = session.get_one(Ticket, ticket_id)
    linked = records.linked_event_ids(session, ticket_id)
    notes = tuple(
        note
        for event in events
        if event.id not in linked and (note := _note(session, ticket, event)) is not None
    )
    return Outbound(_outbound_ticket(session, ticket), notes, last_event_id)


def _outbound_ticket(session: Session, ticket: Ticket) -> OutboundTicket:
    return OutboundTicket(
        reference=ticket.number,
        subject=ticket.subject,
        description=ticket.description,
        ai_summary=ticket.agent_summary,
        type=ticket.type,
        category=ticket.category,
        subcategory=ticket.subcategory,
        priority=ticket.priority,
        status=ticket.status,
        requester=_requester(session, ticket.requester_id),
        verification=ticket.requester_verification,
    )


def _requester(session: Session, employee_id: int | None) -> Requester | None:
    if employee_id is None:
        return None
    code, full_name, username = session.execute(
        select(Employee.code, Employee.full_name, Account.username)
        .outerjoin(Account, Account.employee_id == Employee.id)
        .where(Employee.id == employee_id)
    ).one()
    return Requester(code, full_name, username)


def _note(session: Session, ticket: Ticket, event: TicketEvent) -> OutboundNote | None:
    if event.event_type == TicketEventType.REQUESTER_REPLY.value:
        kind = NoteKind.REQUESTER_REPLY
        return OutboundNote(ticket.number, event.id, kind, event.payload["text"])
    kind = _note_kind(session, ticket, event)
    return None if kind is None else OutboundNote(ticket.number, event.id, kind)


def _note_kind(session: Session, ticket: Ticket, event: TicketEvent) -> NoteKind | None:
    status = event.payload.get(
        "status" if event.event_type == TicketEventType.CREATED.value else "to"
    )
    if status == TicketStatus.PENDING_APPROVAL.value:
        # Telling IT to wait is wrong once there is a decision.
        waiting = ticket.status == TicketStatus.PENDING_APPROVAL.value
        return NoteKind.AWAITING_APPROVAL if waiting else None
    if status == TicketStatus.REJECTED.value:
        return NoteKind.REJECTED
    if status == TicketStatus.CANCELLED.value:
        return _cancel_kind(session, ticket, event)
    if event.payload.get("from") == TicketStatus.PENDING_APPROVAL.value:
        return NoteKind.APPROVED
    return None


def _cancel_kind(session: Session, ticket: Ticket, event: TicketEvent) -> NoteKind:
    if ticket.parent_ticket_id is not None:
        return NoteKind.CANCELLED_AS_DUPLICATE
    if event.actor_id is not None and event.actor_id == ticket.requester_id:
        return NoteKind.CANCELLED_BY_REQUESTER
    if event.actor_type == TicketActorType.STAFF.value:
        return NoteKind.CANCELLED_BY_IT
    # A requester who withdraws an approval request cancels the ticket through the system.
    withdrawn = session.scalar(
        select(ApprovalRequest.id).where(
            ApprovalRequest.ticket_id == ticket.id,
            ApprovalRequest.decision_note == WITHDRAWN_NOTE,
        )
    )
    return NoteKind.CANCELLED_BY_SYSTEM if withdrawn is None else NoteKind.CANCELLED_BY_REQUESTER
