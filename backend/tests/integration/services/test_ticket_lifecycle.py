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


def test_the_deadline_skips_the_weekend():
    assert ticket_lifecycle.auto_close_deadline(RESOLVED_THURSDAY) == DEADLINE_AFTER_WEEKEND
    assert ticket_lifecycle.auto_close_deadline(RESOLVED_MONDAY) == DEADLINE_MIDWEEK


@pytest.mark.parametrize(
    ("resolved_at", "deadline"),
    [(RESOLVED_MONDAY, DEADLINE_MIDWEEK), (RESOLVED_THURSDAY, DEADLINE_AFTER_WEEKEND)],
    ids=["midweek", "over_weekend"],
)
def test_a_ticket_closes_at_the_deadline_and_not_a_minute_before(
    session, frozen_clock, policy, conversation, world, resolved_at, deadline
):
    ticket = resolved_ticket(session, conversation, world, resolved_at, frozen_clock)

    frozen_clock.advance(deadline - timedelta(minutes=1) - frozen_clock.now())
    assert run_job(session, policy, frozen_clock) == []
    assert ticket.status == "resolved"

    frozen_clock.advance(timedelta(minutes=1))
    assert run_job(session, policy, frozen_clock) == [ticket.number]
    assert ticket.status == "closed"
    assert ticket.closed_at == deadline


def test_three_calendar_days_over_a_weekend_is_not_enough(
    session, frozen_clock, policy, conversation, world
):
    ticket = resolved_ticket(session, conversation, world, RESOLVED_THURSDAY, frozen_clock)

    frozen_clock.advance(timedelta(days=3))  # Sunday 10:00

    assert run_job(session, policy, frozen_clock) == []
    assert ticket.status == "resolved"


def test_running_again_changes_nothing(session, frozen_clock, policy, conversation, world):
    ticket = resolved_ticket(session, conversation, world, RESOLVED_MONDAY, frozen_clock)
    frozen_clock.advance(timedelta(days=10))
    assert run_job(session, policy, frozen_clock) == [ticket.number]
    events_after_first = len(events_of(session, ticket))
    audit_after_first = len(session.scalars(select(AuditLog)).all())

    assert run_job(session, policy, frozen_clock) == []

    assert len(events_of(session, ticket)) == events_after_first
    assert len(session.scalars(select(AuditLog)).all()) == audit_after_first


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


def test_a_ticket_past_the_deadline_cannot_be_reopened_before_the_job_has_closed_it(
    session, frozen_clock, policy, conversation, world
):
    ticket = resolved_ticket(session, conversation, world, RESOLVED_MONDAY, frozen_clock)
    frozen_clock.advance(timedelta(days=30))

    with pytest.raises(DomainError) as caught:
        reopen(
            session, logged_in_ctx(world.alice.id, conversation.id), ticket, policy, frozen_clock
        )

    assert caught.value.code == "reopen_window_closed"


def test_someone_elses_ticket_is_not_found(session, frozen_clock, policy, conversation, world):
    ticket = resolved_ticket(session, conversation, world, RESOLVED_MONDAY, frozen_clock)

    with pytest.raises(NotFoundError):
        reopen(session, logged_in_ctx(world.bob.id, conversation.id), ticket, policy, frozen_clock)

    assert (ticket.status, ticket.reopen_count) == ("resolved", 0)


def test_nobody_reopens_a_ticket_that_has_no_requester(
    session, frozen_clock, policy, conversation, world
):
    anonymous = ActionContext(channel="agent", conversation_id=conversation.id, source_key="s")
    ticket, _ = filing.open_ticket(
        session, anonymous, incident_draft(), clock=frozen_clock, status=S.RESOLVED
    )
    assert ticket.requester_id is None

    with pytest.raises(NotFoundError):
        reopen(session, anonymous, ticket, policy, frozen_clock)

    assert ticket.status == "resolved"


@pytest.mark.parametrize("status", [S.NEW, S.CLOSED], ids=lambda s: s.value)
def test_only_a_resolved_ticket_can_be_reopened(
    session, frozen_clock, policy, conversation, world, status
):
    ctx = logged_in_ctx(world.alice.id, conversation.id)
    ticket = resolved_ticket(session, conversation, world, RESOLVED_MONDAY, frozen_clock)
    if status == S.NEW:
        ticket, _ = filing.open_ticket(
            session, ctx, incident_draft(service_code="SV-99"), clock=frozen_clock
        )
    else:
        transitions.change_status(session, STAFF, ticket, S.CLOSED, clock=frozen_clock)

    with pytest.raises(DomainError) as caught:
        reopen(session, ctx, ticket, policy, frozen_clock)

    assert caught.value.code == "ticket_not_resolved"
    assert ticket.status == status.value


@pytest.mark.parametrize("reason", ["", "   ", "x" * 301])
def test_the_reason_is_required_and_bounded(
    session, frozen_clock, policy, conversation, world, reason
):
    ticket = resolved_ticket(session, conversation, world, RESOLVED_MONDAY, frozen_clock)

    with pytest.raises(DomainError) as caught:
        reopen(
            session,
            logged_in_ctx(world.alice.id, conversation.id),
            ticket,
            policy,
            frozen_clock,
            reason,
        )

    assert caught.value.code == "invalid_ticket_text"


def test_a_ticket_can_be_reopened_again_after_it_is_resolved_again(
    session, frozen_clock, policy, conversation, world
):
    """The SRS sets no limit on reopening, only the count."""
    ctx = logged_in_ctx(world.alice.id, conversation.id)
    ticket = resolved_ticket(session, conversation, world, RESOLVED_MONDAY, frozen_clock)
    for expected in (1, 2):
        reopen(session, ctx, ticket, policy, frozen_clock)
        for step in (S.IN_PROGRESS, S.RESOLVED):
            transitions.change_status(session, STAFF, ticket, step, clock=frozen_clock)
        assert ticket.reopen_count == expected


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


def test_the_unanswered_deadline_skips_the_weekend():
    assert ticket_lifecycle.unanswered_deadline(PENDING_MONDAY) == PENDING_DEADLINE_MONDAY
    assert ticket_lifecycle.unanswered_deadline(PENDING_THURSDAY) == PENDING_DEADLINE_THURSDAY


@pytest.mark.parametrize(
    ("since", "deadline"),
    [
        (PENDING_MONDAY, PENDING_DEADLINE_MONDAY),
        (PENDING_THURSDAY, PENDING_DEADLINE_THURSDAY),
    ],
    ids=["midweek", "over_weekend"],
)
def test_a_ticket_with_no_reply_resolves_at_the_deadline_and_not_a_minute_before(
    session, frozen_clock, policy, conversation, world, since, deadline
):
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


def test_resolving_again_changes_nothing(session, frozen_clock, policy, conversation, world):
    pending_user_ticket(session, conversation, world, PENDING_MONDAY, frozen_clock)
    frozen_clock.advance(timedelta(days=10))
    run_lifecycle(session, policy, frozen_clock)
    audit_after_first = len(session.scalars(select(AuditLog)).all())

    again = run_lifecycle(session, policy, frozen_clock)

    assert (again["resolved"], again["closed"], again["skipped"]) == ([], [], [])
    assert len(session.scalars(select(AuditLog)).all()) == audit_after_first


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


def test_a_ticket_that_cannot_be_processed_is_skipped_and_the_others_still_close(
    session, frozen_clock, policy, conversation, world, caplog
):
    broken = resolved_ticket(session, conversation, world, RESOLVED_MONDAY, frozen_clock)
    good, _ = filing.open_ticket(
        session,
        logged_in_ctx(world.alice.id, conversation.id),
        incident_draft(service_code="SV-99"),
        clock=frozen_clock,
        status=S.RESOLVED,
    )
    broken.resolved_at = None
    session.flush()
    frozen_clock.advance(timedelta(days=10))

    with caplog.at_level("ERROR"):
        data = run_lifecycle(session, policy, frozen_clock)

    assert data["skipped"] == [broken.number]
    assert data["closed"] == [good.number]
    assert (broken.status, good.status) == ("resolved", "closed")
    assert broken.number in caplog.text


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
