"""Status changes of a ticket (WORKFLOWS 3.1) and what follows from them: the SLA clock
(FR-TKT-07), the timestamps, the outbox event and the notice to the requesters of duplicates.

``change_status`` makes no policy check and writes no audit row; the services that call it do.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock, local_iso
from helpdesk.core.errors import DomainError
from helpdesk.models.enums import (
    FINAL_TICKET_STATUSES,
    SLA_PAUSED_STATUSES,
    ConversationEventKind,
    TicketEventType,
    TicketStatus,
)
from helpdesk.models.itsm import Ticket, TicketEvent
from helpdesk.policy.context import ActionContext
from helpdesk.services.context import system_context
from helpdesk.services.conversation import events
from helpdesk.services.tickets import history, sla

# Read by the requester of a duplicate, so neither text names the original ticket.
_PARENT_RESOLVED_NOTICE = (
    "Yêu cầu gốc mà ticket này trùng với đã được giải quyết. Nếu vấn đề của bạn vẫn còn, hãy "
    "tạo yêu cầu mới."
)
_PARENT_DROPPED_NOTICE = (
    "Yêu cầu gốc mà ticket này trùng với đã được hủy hoặc từ chối nên sẽ không được xử lý tiếp. "
    "Nếu bạn vẫn cần hỗ trợ, hãy tạo yêu cầu mới."
)
# Keyed by the status the original reaches; also the once-only mark on the notice event.
_PARENT_NOTICES = {
    TicketStatus.RESOLVED: ("resolved", _PARENT_RESOLVED_NOTICE),
    TicketStatus.CANCELLED: ("dropped", _PARENT_DROPPED_NOTICE),
    TicketStatus.REJECTED: ("dropped", _PARENT_DROPPED_NOTICE),
}

_S = TicketStatus
# WORKFLOWS 3.1; cancelled is reachable from every open status (FR-TKT-02).
TRANSITIONS: dict[TicketStatus, frozenset[TicketStatus]] = {
    _S.NEW: frozenset({_S.TRIAGED, _S.CANCELLED}),
    _S.TRIAGED: frozenset({_S.IN_PROGRESS, _S.CANCELLED}),
    _S.IN_PROGRESS: frozenset({_S.PENDING_USER, _S.RESOLVED, _S.CANCELLED}),
    _S.PENDING_USER: frozenset({_S.IN_PROGRESS, _S.RESOLVED, _S.CANCELLED}),
    _S.PENDING_APPROVAL: frozenset({_S.RESOLVED, _S.TRIAGED, _S.REJECTED, _S.CANCELLED}),
    _S.RESOLVED: frozenset({_S.TRIAGED, _S.CLOSED}),
    _S.CLOSED: frozenset(),
    _S.REJECTED: frozenset(),
    _S.CANCELLED: frozenset(),
}
_RUNNING = (_S.NEW, _S.TRIAGED, _S.IN_PROGRESS)  # the resolution clock runs


def _pause_clock(session: Session, ctx: ActionContext, ticket: Ticket, now: datetime) -> None:
    ticket.sla_paused_since = now
    history.add_event(session, ctx, ticket, TicketEventType.SLA_PAUSED, now)


def _resume_clock(
    session: Session, ctx: ActionContext, ticket: Ticket, paused_since: datetime, now: datetime
) -> None:
    """Moves the resolution deadline by the working time the pause lasted (FR-TKT-07).
    ``sla_paused_seconds`` counts that same working time, the amount the deadline moved."""
    due, paused = sla.shifted_by_pause(ticket.sla_resolve_due, paused_since, now)
    ticket.sla_resolve_due = due
    ticket.sla_paused_seconds += int(paused.total_seconds())
    ticket.sla_paused_since = None
    history.add_event(
        session,
        ctx,
        ticket,
        TicketEventType.SLA_RESUMED,
        now,
        {"paused_working_seconds": int(paused.total_seconds()), "sla_resolve_due": local_iso(due)},
    )


def _flag_breach(session: Session, ctx: ActionContext, ticket: Ticket, now: datetime) -> None:
    ticket.sla_breached = True
    history.add_event(session, ctx, ticket, TicketEventType.SLA_BREACHED, now)


def is_breached(ticket: Ticket, now: datetime) -> bool:
    """What people are shown: the stored flag, or a deadline that has passed since the system job
    last ran (there is no scheduler)."""
    return ticket.sla_breached or (
        TicketStatus(ticket.status) in _RUNNING and _overdue_while_running(ticket, now)
    )


def _overdue_while_running(ticket: Ticket, now: datetime) -> bool:
    return (
        not ticket.sla_breached
        and ticket.sla_paused_since is None
        and sla.is_overdue(ticket.sla_resolve_due, now)
    )


def change_status(
    session: Session,
    ctx: ActionContext,
    ticket: Ticket,
    to: TicketStatus,
    *,
    clock: Clock,
    note: str | None = None,
    announce: bool = True,
    reopen_reason: str | None = None,
    public_note: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Validated transition (WORKFLOWS 3.1) with SLA pause or resume, timestamps and events.

    A change that does not come from the agent channel is also published to the conversation
    that owns the ticket, so the agent can tell the user on the next turn. ``announce=False``
    is for a caller that publishes a more specific event for the same change. ``reopen_reason`` is
    the requester's own words; it goes to the ``reopened`` event, which the requester can read
    (``note`` is for IT and does not). ``public_note`` is likewise for the requester: a reason the
    system gives for a change nobody asked for; the conversation gets it too. ``details`` are
    extra facts for the events of this change; the requester reads only those that
    ``ticket_views`` lists.

    Ending a ticket that has duplicates tells each of their requesters, once per outcome.
    """
    session.refresh(ticket, with_for_update=True)
    current = TicketStatus(ticket.status)
    if to not in TRANSITIONS[current]:
        raise DomainError(
            "invalid_ticket_transition",
            "Ticket không chuyển được từ trạng thái hiện tại sang trạng thái này.",
        )
    now = clock.now()
    paused_before = ticket.sla_paused_since is not None
    paused_after = to in SLA_PAUSED_STATUSES
    ticket.status = to.value
    ticket.updated_at = now
    if ticket.sla_paused_since is not None and not paused_after:
        _resume_clock(session, ctx, ticket, ticket.sla_paused_since, now)
    elif paused_after and not paused_before:
        _pause_clock(session, ctx, ticket, now)
    _apply_timestamps(session, ctx, ticket, current, to, now, reopen_reason, details)
    if to not in FINAL_TICKET_STATUSES and _overdue_while_running(ticket, now):
        _flag_breach(session, ctx, ticket, now)
    payload: dict[str, Any] = {"from": current.value, "to": to.value, **(details or {})}
    if note:
        payload["note"] = note
    if public_note:
        payload["public_note"] = public_note
    history.add_event(session, ctx, ticket, TicketEventType.STATUS_CHANGED, now, payload)
    session.flush()
    if announce and ticket.conversation_id is not None and ctx.channel != "agent":
        _publish_status(session, clock, ticket.conversation_id, ticket, current, public_note)
    if to in _PARENT_NOTICES:
        _notify_duplicates(session, ctx, ticket, to, clock)


def _publish_status(
    session: Session,
    clock: Clock,
    conversation_id: int,
    ticket: Ticket,
    previous: TicketStatus,
    note: str | None,
) -> None:
    payload = {
        "ticket_number": ticket.number,
        "from_status": previous.value,
        "to_status": ticket.status,
    }
    if note:
        payload["note"] = note
    events.publish(
        session,
        clock,
        conversation_id,
        ConversationEventKind.TICKET_STATUS_CHANGED,
        payload,
    )


def _already_told(session: Session, duplicate: Ticket, outcome: str) -> bool:
    return (
        session.scalars(
            select(TicketEvent.id).where(
                TicketEvent.ticket_id == duplicate.id,
                TicketEvent.event_type == TicketEventType.LINKED.value,
                TicketEvent.payload["parent_outcome"].astext == outcome,
            )
        ).first()
        is not None
    )


def _notify_duplicates(
    session: Session, ctx: ActionContext, parent: Ticket, to: TicketStatus, clock: Clock
) -> None:
    """The duplicate keeps its own status; the event is written as the system so that it says
    nothing about who ended the original."""
    outcome, notice = _PARENT_NOTICES[to]
    system = system_context(ctx)
    duplicates = session.scalars(
        select(Ticket).where(Ticket.parent_ticket_id == parent.id).order_by(Ticket.id)
    ).all()
    for duplicate in duplicates:
        if _already_told(session, duplicate, outcome):
            continue
        now = clock.now()
        duplicate.updated_at = now
        history.add_event(
            session,
            system,
            duplicate,
            TicketEventType.LINKED,
            now,
            {"public_note": notice, "parent_outcome": outcome},
        )
        if duplicate.conversation_id is not None:
            _publish_status(
                session,
                clock,
                duplicate.conversation_id,
                duplicate,
                TicketStatus(duplicate.status),
                notice,
            )


def _apply_timestamps(
    session: Session,
    ctx: ActionContext,
    ticket: Ticket,
    current: TicketStatus,
    to: TicketStatus,
    now: datetime,
    reopen_reason: str | None,
    details: dict[str, Any] | None,
) -> None:
    if to == TicketStatus.RESOLVED:
        ticket.resolved_at = now
    elif to == TicketStatus.CLOSED:
        ticket.closed_at = now
    elif current == TicketStatus.RESOLVED and to == TicketStatus.TRIAGED:
        ticket.resolved_at = None
        ticket.reopen_count += 1
        payload = dict(details or {})
        if reopen_reason:
            payload["reason"] = reopen_reason
        history.add_event(session, ctx, ticket, TicketEventType.REOPENED, now, payload)


def mark_overdue_tickets(session: Session, ctx: ActionContext, *, clock: Clock) -> list[str]:
    """Set ``sla_breached`` on running open tickets past their deadline and return their numbers;
    for the system job (FR-TKT-07)."""
    now = clock.now()
    overdue = session.scalars(
        select(Ticket)
        .where(
            Ticket.status.in_([s.value for s in _RUNNING]),
            Ticket.sla_breached.is_(False),
            Ticket.sla_resolve_due < now,
        )
        .order_by(Ticket.id)
        .with_for_update()
    ).all()
    for ticket in overdue:
        _flag_breach(session, ctx, ticket, now)
    return [ticket.number for ticket in overdue]
