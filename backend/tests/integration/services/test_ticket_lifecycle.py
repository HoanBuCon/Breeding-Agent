"""FR-TKT-08: closing resolved tickets after 3 working days, and reopening before that.

2026-01-08 is a Thursday. All times below are Vietnam time (working hours 08:00-17:30, Mon-Fri).
"""

from datetime import datetime, timedelta

import pytest
from company_rows import add_conversation, build_world
from sqlalchemy import select
from ticket_rows import events_of, incident_draft, logged_in_ctx

from helpdesk.core.clock import VIETNAM_TIME, FrozenClock
from helpdesk.core.errors import DomainError, ForbiddenError, NotFoundError
from helpdesk.models.audit import AuditLog
from helpdesk.models.conversations import ConversationEvent
from helpdesk.models.enums import TicketEventType, TicketStatus
from helpdesk.models.itsm import Ticket
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.desk import requester_view, ticket_lifecycle
from helpdesk.services.tickets import filing, history, transitions

S = TicketStatus
SYSTEM = ActionContext(channel="system")
STAFF = ActionContext(channel="portal", role="it_agent", actor_employee_id=1, source_key="s")


def vn(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 1, day, hour, minute, tzinfo=VIETNAM_TIME)


# Resolved on a Thursday 10:00: Thursday 7.5h, Friday 9.5h, Monday 9.5h, Tuesday 2h.
RESOLVED_THURSDAY = vn(8, 10)
DEADLINE_AFTER_WEEKEND = vn(13, 10)
# Resolved on a Monday 09:00: it ends on Thursday 09:00, no weekend in between.
RESOLVED_MONDAY = vn(5, 9)
DEADLINE_MIDWEEK = vn(8, 9)


@pytest.fixture
def policy(frozen_clock) -> PolicyEngine:
    return PolicyEngine(frozen_clock)


@pytest.fixture
def world(owner_session):
    return build_world(owner_session, locked=False)


@pytest.fixture
def conversation(owner_session, world):
    return add_conversation(owner_session)


def resolved_ticket(session, conversation, world, at: datetime, clock: FrozenClock) -> Ticket:
    """Resolved at ``at`` for Alice; the clock is left at ``at``."""
    clock.advance(at - clock.now())
    ticket, _ = filing.open_ticket(
        session,
        logged_in_ctx(world.alice.id, conversation.id),
        incident_draft(),
        clock=clock,
        status=S.RESOLVED,
    )
    return ticket


def run_job(session, policy, clock) -> list[str]:
    result = ticket_lifecycle.close_resolved_tickets(session, SYSTEM, policy=policy, clock=clock)
    assert result.ok
    return result.data["closed"]


def reopen(session, ctx, ticket, policy, clock, reason="Vẫn lỗi") -> dict:
    result = ticket_lifecycle.reopen_ticket(
        session, ctx, ticket.number, reason, policy=policy, clock=clock
    )
    assert result.ok
    return result.data


def test_a_ticket_closes_after_three_working_days_and_not_a_minute_before(
    session, frozen_clock, policy, conversation, world
):
    ticket = resolved_ticket(session, conversation, world, RESOLVED_THURSDAY, frozen_clock)

    frozen_clock.advance(DEADLINE_AFTER_WEEKEND - timedelta(minutes=1) - frozen_clock.now())
    assert run_job(session, policy, frozen_clock) == []
    assert ticket.status == "resolved"

    frozen_clock.advance(timedelta(minutes=1))
    assert run_job(session, policy, frozen_clock) == [ticket.number]
    assert (ticket.status, ticket.closed_at) == ("closed", DEADLINE_AFTER_WEEKEND)
    assert run_job(session, policy, frozen_clock) == []


def test_only_resolved_tickets_are_closed(session, frozen_clock, policy, conversation, world):
    ctx = logged_in_ctx(world.alice.id, conversation.id)
    made: dict[TicketStatus, Ticket] = {}
    for index, (status, steps) in enumerate(
        {
            S.NEW: [],
            S.TRIAGED: [S.TRIAGED],
            S.IN_PROGRESS: [S.TRIAGED, S.IN_PROGRESS],
            S.PENDING_USER: [S.TRIAGED, S.IN_PROGRESS, S.PENDING_USER],
            S.CANCELLED: [S.CANCELLED],
        }.items()
    ):
        draft = incident_draft(service_code=f"SV-{index}")
        made[status], _ = filing.open_ticket(session, ctx, draft, clock=frozen_clock)
        for step in steps:
            transitions.change_status(session, STAFF, made[status], step, clock=frozen_clock)
    made[S.PENDING_APPROVAL], _ = filing.open_ticket(
        session,
        ctx,
        incident_draft(service_code="SV-PA"),
        clock=frozen_clock,
        status=S.PENDING_APPROVAL,
    )
    frozen_clock.advance(timedelta(days=60))

    assert run_job(session, policy, frozen_clock) == []

    assert {status: ticket.status for status, ticket in made.items()} == {
        status: status.value for status in made
    }


def test_closing_is_recorded_as_a_system_action(
    session, owner_session, frozen_clock, policy, conversation, world
):
    ticket = resolved_ticket(session, conversation, world, RESOLVED_MONDAY, frozen_clock)
    frozen_clock.advance(timedelta(days=10))
    now = frozen_clock.now()

    run_job(session, policy, frozen_clock)

    (auto_closed,) = events_of(session, ticket, "auto_closed")
    assert (auto_closed.actor_type, auto_closed.created_at) == ("system", now)
    assert auto_closed.payload["after_working_days"] == 3
    assert [e.payload for e in events_of(session, ticket, "status_changed")][-1] == {
        "from": "resolved",
        "to": "closed",
    }
    audit = session.scalars(select(AuditLog).where(AuditLog.ticket_id == ticket.id)).one()
    assert (audit.action, audit.outcome, audit.actor_type) == (
        "ticket.auto_close",
        "success",
        "system",
    )
    told = session.scalars(select(ConversationEvent)).all()
    assert [(e.kind, e.payload["to_status"]) for e in told] == [("ticket_status_changed", "closed")]


def test_the_closing_job_refuses_any_other_channel(session, frozen_clock, policy):
    for ctx in (STAFF, logged_in_ctx(1, None)):
        with pytest.raises(ForbiddenError):
            ticket_lifecycle.close_resolved_tickets(session, ctx, policy=policy, clock=frozen_clock)


def test_the_requester_reopens_before_the_deadline(
    session, frozen_clock, policy, conversation, world
):
    ticket = resolved_ticket(session, conversation, world, RESOLVED_MONDAY, frozen_clock)
    frozen_clock.advance(DEADLINE_MIDWEEK - timedelta(minutes=1) - frozen_clock.now())

    data = reopen(
        session, logged_in_ctx(world.alice.id, conversation.id), ticket, policy, frozen_clock
    )

    assert (ticket.status, ticket.reopen_count, ticket.resolved_at) == ("triaged", 1, None)
    assert data["reopen_count"] == 1
    (event,) = events_of(session, ticket, "reopened")
    assert event.payload == {"reason": "Vẫn lỗi"}
    assert event.actor_type == "agent"
    audit = session.scalars(
        select(AuditLog).where(AuditLog.ticket_id == ticket.id, AuditLog.action == "ticket.reopen")
    ).one()
    assert audit.outcome == "success"


def test_reopening_at_the_deadline_is_too_late(session, frozen_clock, policy, conversation, world):
    ticket = resolved_ticket(session, conversation, world, RESOLVED_MONDAY, frozen_clock)
    frozen_clock.advance(DEADLINE_MIDWEEK - frozen_clock.now())

    with pytest.raises(DomainError) as caught:
        reopen(
            session, logged_in_ctx(world.alice.id, conversation.id), ticket, policy, frozen_clock
        )

    assert caught.value.code == "reopen_window_closed"
    assert (ticket.status, ticket.reopen_count) == ("resolved", 0)


def test_someone_elses_ticket_is_not_found(session, frozen_clock, policy, conversation, world):
    ticket = resolved_ticket(session, conversation, world, RESOLVED_MONDAY, frozen_clock)

    with pytest.raises(NotFoundError):
        reopen(session, logged_in_ctx(world.bob.id, conversation.id), ticket, policy, frozen_clock)

    assert (ticket.status, ticket.reopen_count) == ("resolved", 0)


def test_a_closed_ticket_cannot_be_reopened(session, frozen_clock, policy, conversation, world):
    ctx = logged_in_ctx(world.alice.id, conversation.id)
    ticket = resolved_ticket(session, conversation, world, RESOLVED_MONDAY, frozen_clock)
    transitions.change_status(session, STAFF, ticket, S.CLOSED, clock=frozen_clock)

    with pytest.raises(DomainError) as caught:
        reopen(session, ctx, ticket, policy, frozen_clock)

    assert caught.value.code == "ticket_not_resolved"
    assert ticket.status == "closed"


def test_the_reason_is_required_and_bounded(session, frozen_clock, policy, conversation, world):
    ticket = resolved_ticket(session, conversation, world, RESOLVED_MONDAY, frozen_clock)
    ctx = logged_in_ctx(world.alice.id, conversation.id)

    for reason in ("   ", "x" * 301):
        with pytest.raises(DomainError) as caught:
            reopen(session, ctx, ticket, policy, frozen_clock, reason)
        assert caught.value.code == "invalid_ticket_text"


# Waiting for the user since Monday 09:00: five working days end on Monday 09:00 a week later.
PENDING_MONDAY = vn(5, 9)
PENDING_DEADLINE_MONDAY = vn(12, 9)
# Waiting since Thursday 10:00: the weekend does not count, so the deadline is Thursday 10:00.
PENDING_THURSDAY = vn(8, 10)
PENDING_DEADLINE_THURSDAY = vn(15, 10)


def pending_user_ticket(session, conversation, world, at: datetime, clock, code="SV-12") -> Ticket:
    """In ``pending_user`` since ``at``; the clock is left at ``at``."""
    clock.advance(at - clock.now())
    ticket, _ = filing.open_ticket(
        session,
        logged_in_ctx(world.alice.id, conversation.id),
        incident_draft(service_code=code),
        clock=clock,
    )
    for step in (S.TRIAGED, S.IN_PROGRESS, S.PENDING_USER):
        transitions.change_status(session, STAFF, ticket, step, clock=clock)
    return ticket


def run_lifecycle(session, policy, clock) -> dict:
    result = ticket_lifecycle.apply_ticket_lifecycle(session, SYSTEM, policy=policy, clock=clock)
    assert result.ok
    return result.data


def test_a_ticket_with_no_reply_resolves_at_the_deadline_and_not_a_minute_before(
    session, frozen_clock, policy, conversation, world
):
    since, deadline = PENDING_THURSDAY, PENDING_DEADLINE_THURSDAY
    ticket = pending_user_ticket(session, conversation, world, since, frozen_clock)

    frozen_clock.advance(deadline - timedelta(minutes=1) - frozen_clock.now())
    assert run_lifecycle(session, policy, frozen_clock)["resolved"] == []
    assert ticket.status == "pending_user"

    frozen_clock.advance(timedelta(minutes=1))
    assert run_lifecycle(session, policy, frozen_clock)["resolved"] == [ticket.number]
    assert (ticket.status, ticket.resolved_at) == ("resolved", deadline)


def test_a_reply_restarts_the_wait(session, frozen_clock, policy, conversation, world):
    ticket = pending_user_ticket(session, conversation, world, PENDING_MONDAY, frozen_clock)
    frozen_clock.advance(vn(7, 9) - frozen_clock.now())
    transitions.change_status(session, STAFF, ticket, S.IN_PROGRESS, clock=frozen_clock)
    transitions.change_status(session, STAFF, ticket, S.PENDING_USER, clock=frozen_clock)

    frozen_clock.advance(PENDING_DEADLINE_MONDAY - frozen_clock.now())

    assert run_lifecycle(session, policy, frozen_clock)["resolved"] == []
    assert ticket.status == "pending_user"


def test_the_ticket_it_resolves_is_not_closed_in_the_same_run(
    session, frozen_clock, policy, conversation, world
):
    ticket = pending_user_ticket(session, conversation, world, PENDING_MONDAY, frozen_clock)
    frozen_clock.advance(timedelta(days=60))

    first = run_lifecycle(session, policy, frozen_clock)

    assert (first["resolved"], first["closed"]) == ([ticket.number], [])
    assert ticket.status == "resolved"
    frozen_clock.advance(timedelta(days=5))
    assert run_lifecycle(session, policy, frozen_clock)["closed"] == [ticket.number]


def test_only_pending_user_tickets_are_resolved_for_no_reply(
    session, frozen_clock, policy, conversation, world
):
    ctx = logged_in_ctx(world.alice.id, conversation.id)
    others = []
    for index, steps in enumerate([[], [S.TRIAGED], [S.TRIAGED, S.IN_PROGRESS]]):
        ticket, _ = filing.open_ticket(
            session, ctx, incident_draft(service_code=f"SV-{index}"), clock=frozen_clock
        )
        for step in steps:
            transitions.change_status(session, STAFF, ticket, step, clock=frozen_clock)
        others.append(ticket)
    approval, _ = filing.open_ticket(
        session,
        ctx,
        incident_draft(service_code="SV-PA"),
        clock=frozen_clock,
        status=S.PENDING_APPROVAL,
    )
    frozen_clock.advance(timedelta(days=60))

    assert run_lifecycle(session, policy, frozen_clock)["resolved"] == []

    assert [t.status for t in [*others, approval]] == [
        "new",
        "triaged",
        "in_progress",
        "pending_approval",
    ]


def test_resolving_for_no_reply_is_recorded_and_the_requester_can_read_why(
    session, frozen_clock, policy, conversation, world
):
    ticket = pending_user_ticket(session, conversation, world, PENDING_MONDAY, frozen_clock)
    frozen_clock.advance(PENDING_DEADLINE_MONDAY - frozen_clock.now())

    run_lifecycle(session, policy, frozen_clock)

    last = events_of(session, ticket, "status_changed")[-1]
    assert (last.actor_type, last.payload["from"], last.payload["to"]) == (
        "system",
        "pending_user",
        "resolved",
    )
    assert ticket_lifecycle.NO_REPLY_NOTE in last.payload["public_note"]
    audit = session.scalars(select(AuditLog).where(AuditLog.action == "ticket.auto_resolve")).one()
    assert (audit.outcome, audit.ticket_id) == ("success", ticket.id)
    seen = requester_view.my_ticket_detail(
        session,
        ActionContext(channel="portal", actor_employee_id=world.alice.id),
        ticket.number,
        clock=frozen_clock,
    )
    shown = [e for e in seen["events"] if e["payload"].get("to") == "resolved"]
    assert shown[-1]["payload"]["public_note"] == ticket_lifecycle.NO_REPLY_NOTE


def test_a_failure_after_a_partial_write_undoes_that_ticket_only(
    session, frozen_clock, policy, conversation, world, monkeypatch
):
    """The step writes the status and its event before the failing call, so only the savepoint
    around the ticket can put the first ticket back."""
    ctx = logged_in_ctx(world.alice.id, conversation.id)
    made = [
        filing.open_ticket(
            session,
            ctx,
            incident_draft(service_code=f"SV-{n}"),
            clock=frozen_clock,
            status=S.RESOLVED,
        )[0]
        for n in (1, 2, 3)
    ]
    failing = made[1]
    real_add_event = history.add_event

    def add_event_failing_for_one(session_, ctx_, ticket, event_type, *args, **kwargs):
        if ticket.id == failing.id and event_type == TicketEventType.AUTO_CLOSED:
            raise DomainError("injected", "failure after the status was written")
        return real_add_event(session_, ctx_, ticket, event_type, *args, **kwargs)

    monkeypatch.setattr(history, "add_event", add_event_failing_for_one)
    frozen_clock.advance(timedelta(days=10))

    data = run_lifecycle(session, policy, frozen_clock)

    assert data["skipped"] == [failing.number]
    assert data["closed"] == [made[0].number, made[2].number]
    session.expire_all()
    assert [t.status for t in made] == ["closed", "resolved", "closed"]
    assert failing.closed_at is None
    assert events_of(session, failing, "auto_closed") == []
    assert [e.payload["to"] for e in events_of(session, failing, "status_changed")] == []
    audited = session.scalars(
        select(AuditLog.ticket_id).where(AuditLog.action == "ticket.auto_close")
    ).all()
    assert sorted(audited) == sorted([made[0].id, made[2].id])
