from datetime import timedelta

import pytest
from api_support import add_ticket, build_api_world
from company_rows import run_context
from sqlalchemy import select, update

from helpdesk.core.errors import DomainError, ForbiddenError, NotFoundError
from helpdesk.models.audit import AuditLog
from helpdesk.models.enums import SLA_PAUSED_STATUSES, Priority, TicketEventType, TicketStatus
from helpdesk.models.integration import IntegrationState
from helpdesk.models.itsm import Ticket, TicketEvent
from helpdesk.models.org import Account
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.context import build_portal_context
from helpdesk.services.desk import desk_actions, ticket_queue
from helpdesk.services.tickets.history import add_event


@pytest.fixture
def rc(settings, app_engine, frozen_clock, seeded_rng):
    return run_context(settings, app_engine, frozen_clock, seeded_rng)


@pytest.fixture
def people(owner_session):
    return build_api_world(owner_session)


@pytest.fixture
def ctx_of(session):
    def build(employee):
        return build_portal_context(session, employee.id, policy_mode="enforce", request_id="test")

    return build


def number_of(rc, people) -> str:
    return add_ticket(rc, people.alice)


def test_the_history_follows_the_order_of_writing_not_the_timestamps(
    session, people, rc, ctx_of, frozen_clock
):
    number = number_of(rc, people)
    dave = ctx_of(people.dave)
    ticket = session.scalars(select(Ticket)).one()
    just_before = frozen_clock.now() - timedelta(milliseconds=4)
    add_event(session, dave, ticket, TicketEventType.ESCALATED, just_before, {})
    session.flush()

    detail = ticket_queue.ticket_detail(session, dave, number, clock=frozen_clock)

    assert [event["event_type"] for event in detail["events"]] == ["created", "escalated"]


def test_the_desk_actions_are_refused_to_an_employee_and_the_refusal_is_audited(
    session, people, rc, ctx_of, frozen_clock
):
    number = number_of(rc, people)
    policy = PolicyEngine(frozen_clock)
    ctx = ctx_of(people.bob)

    results = [
        desk_actions.claim_ticket(session, ctx, number, policy=policy, clock=frozen_clock),
        desk_actions.triage_ticket(
            session, ctx, number, priority=Priority.P1, note=None, policy=policy, clock=frozen_clock
        ),
        desk_actions.change_ticket_status(
            session,
            ctx,
            number,
            TicketStatus.CANCELLED,
            note=None,
            policy=policy,
            clock=frozen_clock,
        ),
        desk_actions.add_ticket_note(
            session, ctx, number, "ghi", policy=policy, clock=frozen_clock
        ),
        desk_actions.assign_ticket(
            session, ctx, number, people.dave.code, policy=policy, clock=frozen_clock
        ),
    ]

    assert [r.decision.reason for r in results] == ["staff_only"] * 5
    ticket = session.scalars(select(Ticket)).one()
    assert (ticket.status, ticket.assignee_id, ticket.priority_confirmed) == ("new", None, False)
    assert not session.scalars(select(TicketEvent).where(TicketEvent.event_type != "created")).all()
    denied = session.scalars(select(AuditLog).where(AuditLog.outcome == "denied")).all()
    assert sorted(row.action for row in denied) == [
        "ticket.add_note",
        "ticket.assign",
        "ticket.change_status",
        "ticket.claim",
        "ticket.triage",
    ]
    assert all(row.rule_ids == ["SEC-03"] for row in denied)


@pytest.mark.parametrize("provider", ["simulated", "keycloak"])
def test_a_colleague_without_a_password_here_gets_tickets_only_when_it_is_kept_elsewhere(
    session, owner_session, people, ctx_of, provider
):
    owner_session.execute(
        update(Account).where(Account.employee_id == people.dave.id).values(password_hash=None)
    )
    owner_session.execute(update(IntegrationState).values(identity_provider=provider))
    owner_session.commit()

    staff = ticket_queue.list_staff(session, ctx_of(people.dave))

    assert (people.dave.code in [row["code"] for row in staff]) == (provider == "keycloak")


def test_a_refusal_comes_before_not_found_so_staff_status_is_not_probed(
    session, people, ctx_of, frozen_clock
):
    result = desk_actions.claim_ticket(
        session,
        ctx_of(people.bob),
        "INC-999999",
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )

    assert result.decision.reason == "staff_only"
    with pytest.raises(NotFoundError):
        desk_actions.claim_ticket(
            session,
            ctx_of(people.dave),
            "INC-999999",
            policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        )


def test_the_desk_reads_refuse_an_employee(session, people, rc, ctx_of, frozen_clock):
    number = number_of(rc, people)

    with pytest.raises(ForbiddenError):
        ticket_queue.list_staff(session, ctx_of(people.alice))
    with pytest.raises(ForbiddenError):
        ticket_queue.queue(session, ctx_of(people.alice), clock=frozen_clock)
    with pytest.raises(ForbiddenError):
        ticket_queue.ticket_detail(session, ctx_of(people.alice), number, clock=frozen_clock)


def test_staff_actions_are_audited_with_the_ticket(session, people, rc, ctx_of, frozen_clock):
    number = number_of(rc, people)

    result = desk_actions.claim_ticket(
        session, ctx_of(people.dave), number, policy=PolicyEngine(frozen_clock), clock=frozen_clock
    )

    assert result.ok
    row = session.scalars(select(AuditLog).where(AuditLog.action == "ticket.claim")).one()
    assert row.outcome == "success"
    assert row.actor_id == people.dave.id
    assert row.details["ticket_number"] == number


def test_the_queue_leaves_out_ended_tickets_but_keeps_resolved_ones(
    session, people, rc, ctx_of, frozen_clock
):
    shown = []
    for status in set(TicketStatus) - set(SLA_PAUSED_STATUSES):
        number = number_of(rc, people)
        session.execute(update(Ticket).where(Ticket.number == number).values(status=status.value))
        if status not in (TicketStatus.CLOSED, TicketStatus.REJECTED, TicketStatus.CANCELLED):
            shown.append(number)

    rows, total = ticket_queue.queue(session, ctx_of(people.dave), clock=frozen_clock)

    assert ({row["number"] for row in rows}, total) == (set(shown), len(shown))


def test_the_offered_statuses_are_exactly_the_ones_a_status_change_accepts(
    session, people, rc, ctx_of, frozen_clock
):
    number = number_of(rc, people)
    ctx = ctx_of(people.dave)
    for current in TicketStatus:
        accepted = []
        for to in TicketStatus:
            savepoint = session.begin_nested()
            session.execute(
                update(Ticket)
                .where(Ticket.number == number)
                .values(
                    status=current.value,
                    sla_paused_since=frozen_clock.now() if current in SLA_PAUSED_STATUSES else None,
                )
            )
            session.expire_all()
            try:
                desk_actions.change_ticket_status(
                    session,
                    ctx,
                    number,
                    to,
                    note=None,
                    policy=PolicyEngine(frozen_clock),
                    clock=frozen_clock,
                )
                accepted.append(to)
            except DomainError:
                pass
            finally:
                savepoint.rollback()

        assert ticket_queue.next_statuses(current) == accepted, current
