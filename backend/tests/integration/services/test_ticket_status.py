from datetime import timedelta

import pytest
from company_rows import add_conversation, build_world
from sqlalchemy import select
from ticket_rows import agent_ctx, events_of, incident_draft

from helpdesk.core.errors import DomainError
from helpdesk.models.conversations import ConversationEvent
from helpdesk.models.enums import TicketStatus, TicketType
from helpdesk.models.itsm import Ticket
from helpdesk.policy.context import ActionContext
from helpdesk.services.tickets import filing, transitions
from helpdesk.services.tickets.transitions import TRANSITIONS

S = TicketStatus
ALL_STATUSES = list(TicketStatus)
VALID = [(a, b) for a, targets in TRANSITIONS.items() for b in sorted(targets)]
INVALID = [(a, b) for a in ALL_STATUSES for b in ALL_STATUSES if b not in TRANSITIONS[a]]


def staff_ctx(conversation_id: int | None = None) -> ActionContext:
    return ActionContext(channel="portal", role="it_agent", conversation_id=None, source_key="s")


@pytest.fixture
def conversation(owner_session):
    build_world(owner_session, locked=False)
    return add_conversation(owner_session)


# status -> (status the ticket is created in, transitions that follow)
ROUTES: dict[TicketStatus, tuple[TicketStatus, list[TicketStatus]]] = {
    S.NEW: (S.NEW, []),
    S.RESOLVED: (S.RESOLVED, []),
    S.PENDING_APPROVAL: (S.PENDING_APPROVAL, []),
    S.TRIAGED: (S.NEW, [S.TRIAGED]),
    S.IN_PROGRESS: (S.NEW, [S.TRIAGED, S.IN_PROGRESS]),
    S.PENDING_USER: (S.NEW, [S.TRIAGED, S.IN_PROGRESS, S.PENDING_USER]),
    S.CLOSED: (S.RESOLVED, [S.CLOSED]),
    S.REJECTED: (S.PENDING_APPROVAL, [S.REJECTED]),
    S.CANCELLED: (S.NEW, [S.CANCELLED]),
}


def ticket_in(session, clock, conversation, status: TicketStatus) -> Ticket:
    """Reach ``status`` through the service, so every row is built the way production builds it."""
    initial, steps = ROUTES[status]
    draft = incident_draft(service_code=f"SV-{status.value}")
    ticket, _ = filing.open_ticket(
        session, agent_ctx(conversation.id), draft, clock=clock, status=initial
    )
    for step in steps:
        transitions.change_status(session, staff_ctx(), ticket, step, clock=clock)
    return ticket


@pytest.mark.parametrize(("source", "target"), VALID, ids=lambda s: s.value)
def test_every_valid_transition_is_accepted(session, frozen_clock, conversation, source, target):
    ticket = ticket_in(session, frozen_clock, conversation, source)
    assert ticket.status == source.value

    transitions.change_status(session, staff_ctx(), ticket, target, clock=frozen_clock)

    assert ticket.status == target.value
    session.flush()


@pytest.mark.parametrize(("source", "target"), INVALID, ids=lambda s: s.value)
def test_every_invalid_transition_is_refused_and_leaves_no_trace(
    session, frozen_clock, conversation, source, target
):
    ticket = ticket_in(session, frozen_clock, conversation, source)
    event_count = len(events_of(session, ticket))

    with pytest.raises(DomainError) as caught:
        transitions.change_status(session, staff_ctx(), ticket, target, clock=frozen_clock)

    assert caught.value.code == "invalid_ticket_transition"
    assert ticket.status == source.value
    assert len(events_of(session, ticket)) == event_count


def test_transition_is_recorded_with_actor_and_note(session, frozen_clock, conversation):
    ticket = ticket_in(session, frozen_clock, conversation, S.NEW)

    transitions.change_status(
        session, staff_ctx(), ticket, S.TRIAGED, clock=frozen_clock, note="Đã xác nhận ưu tiên"
    )

    (event,) = events_of(session, ticket, "status_changed")
    assert event.actor_type == "staff"
    assert event.payload == {"from": "new", "to": "triaged", "note": "Đã xác nhận ưu tiên"}


def test_pausing_stops_the_clock_and_resuming_moves_the_deadline(
    session, frozen_clock, conversation
):
    ticket = ticket_in(session, frozen_clock, conversation, S.IN_PROGRESS)
    due_before = ticket.sla_resolve_due

    transitions.change_status(session, staff_ctx(), ticket, S.PENDING_USER, clock=frozen_clock)
    assert ticket.sla_paused_since == frozen_clock.now()
    frozen_clock.advance(timedelta(hours=1))
    transitions.change_status(session, staff_ctx(), ticket, S.IN_PROGRESS, clock=frozen_clock)

    assert ticket.sla_paused_since is None
    assert ticket.sla_paused_seconds == 3600
    assert ticket.sla_resolve_due == due_before + timedelta(hours=1)
    assert len(events_of(session, ticket, "sla_paused")) == 1
    assert len(events_of(session, ticket, "sla_resumed")) == 1


def test_a_pause_overnight_only_counts_working_hours(session, frozen_clock, conversation):
    ticket = ticket_in(session, frozen_clock, conversation, S.IN_PROGRESS)
    transitions.change_status(session, staff_ctx(), ticket, S.PENDING_USER, clock=frozen_clock)
    due_before = ticket.sla_resolve_due

    frozen_clock.advance(timedelta(hours=24))
    transitions.change_status(session, staff_ctx(), ticket, S.IN_PROGRESS, clock=frozen_clock)

    # Monday 15:00 to Tuesday 15:00 in Vietnam holds 2.5 + 7 working hours.
    assert ticket.sla_paused_seconds == int(timedelta(hours=9.5).total_seconds())
    assert ticket.sla_resolve_due > due_before


def test_leaving_pending_approval_by_rejection_also_resumes_the_clock(
    session, frozen_clock, conversation
):
    ticket = ticket_in(session, frozen_clock, conversation, S.PENDING_APPROVAL)

    transitions.change_status(session, staff_ctx(), ticket, S.REJECTED, clock=frozen_clock)

    assert ticket.sla_paused_since is None


def test_resolved_and_closed_set_their_timestamps(session, frozen_clock, conversation):
    ticket = ticket_in(session, frozen_clock, conversation, S.IN_PROGRESS)

    transitions.change_status(session, staff_ctx(), ticket, S.RESOLVED, clock=frozen_clock)
    assert (ticket.resolved_at, ticket.closed_at) == (frozen_clock.now(), None)
    frozen_clock.advance(timedelta(days=3))
    transitions.change_status(session, staff_ctx(), ticket, S.CLOSED, clock=frozen_clock)

    assert ticket.closed_at == frozen_clock.now()


def test_reopening_counts_clears_resolved_at_and_is_recorded(session, frozen_clock, conversation):
    ticket = ticket_in(session, frozen_clock, conversation, S.RESOLVED)

    transitions.change_status(session, staff_ctx(), ticket, S.TRIAGED, clock=frozen_clock)

    assert (ticket.reopen_count, ticket.resolved_at) == (1, None)
    assert len(events_of(session, ticket, "reopened")) == 1


def test_overdue_ticket_is_flagged_once_when_it_changes_state(session, frozen_clock, conversation):
    ticket = ticket_in(session, frozen_clock, conversation, S.NEW)
    frozen_clock.advance(timedelta(days=30))

    transitions.change_status(session, staff_ctx(), ticket, S.TRIAGED, clock=frozen_clock)
    transitions.change_status(session, staff_ctx(), ticket, S.IN_PROGRESS, clock=frozen_clock)

    assert ticket.sla_breached
    assert len(events_of(session, ticket, "sla_breached")) == 1


def test_a_paused_ticket_is_not_flagged_while_the_clock_is_stopped(
    session, frozen_clock, conversation
):
    ticket = ticket_in(session, frozen_clock, conversation, S.IN_PROGRESS)
    transitions.change_status(session, staff_ctx(), ticket, S.PENDING_USER, clock=frozen_clock)

    assert not ticket.sla_breached
    assert transitions.mark_overdue_tickets(session, staff_ctx(), clock=frozen_clock) == []


def test_mark_overdue_tickets_flags_running_tickets_only(session, frozen_clock, conversation):
    running = ticket_in(session, frozen_clock, conversation, S.IN_PROGRESS)
    resolved = ticket_in(session, frozen_clock, conversation, S.RESOLVED)
    frozen_clock.advance(timedelta(days=30))

    flagged = transitions.mark_overdue_tickets(session, staff_ctx(), clock=frozen_clock)

    assert flagged == [running.number]
    assert running.sla_breached and not resolved.sla_breached
    assert transitions.mark_overdue_tickets(session, staff_ctx(), clock=frozen_clock) == []


def test_only_a_running_ticket_past_its_deadline_reads_as_breached(
    session, frozen_clock, conversation
):
    built = {status: ticket_in(session, frozen_clock, conversation, status) for status in S}
    assert not any(transitions.is_breached(t, frozen_clock.now()) for t in built.values())

    later = frozen_clock.now() + timedelta(days=30)

    breached = {status for status, t in built.items() if transitions.is_breached(t, later)}
    assert breached == {S.NEW, S.TRIAGED, S.IN_PROGRESS}


def test_a_change_from_the_portal_is_published_to_the_conversation(
    session, frozen_clock, conversation
):
    ticket = ticket_in(session, frozen_clock, conversation, S.NEW)

    transitions.change_status(session, staff_ctx(), ticket, S.TRIAGED, clock=frozen_clock)

    (event,) = session.scalars(select(ConversationEvent)).all()
    assert (event.kind, event.conversation_id) == ("ticket_status_changed", conversation.id)
    assert event.payload == {
        "ticket_number": ticket.number,
        "from_status": "new",
        "to_status": "triaged",
    }


def test_a_change_made_by_the_agent_is_not_published(session, frozen_clock, conversation):
    ticket = ticket_in(session, frozen_clock, conversation, S.NEW)

    transitions.change_status(
        session, agent_ctx(conversation.id), ticket, S.CANCELLED, clock=frozen_clock
    )

    assert session.scalars(select(ConversationEvent)).all() == []


def test_a_ticket_without_conversation_publishes_nothing(session, frozen_clock, conversation):
    ticket, _ = filing.open_ticket(
        session,
        ActionContext(channel="portal", role="employee", source_key="s"),
        incident_draft(type=TicketType.INQUIRY, impact=None, urgency=None, service_code=None),
        clock=frozen_clock,
    )

    transitions.change_status(session, staff_ctx(), ticket, S.TRIAGED, clock=frozen_clock)

    assert session.scalars(select(ConversationEvent)).all() == []
