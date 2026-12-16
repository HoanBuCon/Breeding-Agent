import pytest
from api_support import add_ticket, build_api_world
from company_rows import run_context
from sqlalchemy import select

from helpdesk.core.errors import ForbiddenError, NotFoundError
from helpdesk.models.audit import AuditLog
from helpdesk.models.enums import Priority, TicketStatus
from helpdesk.models.itsm import Ticket, TicketEvent
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import ticket_portal
from helpdesk.services.context import build_portal_context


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


def test_the_desk_actions_are_refused_to_an_employee_and_the_refusal_is_audited(
    session, people, rc, ctx_of, frozen_clock
):
    number = number_of(rc, people)
    policy = PolicyEngine(frozen_clock)
    ctx = ctx_of(people.bob)

    results = [
        ticket_portal.claim_ticket(session, ctx, number, policy=policy, clock=frozen_clock),
        ticket_portal.triage_ticket(
            session, ctx, number, priority=Priority.P1, note=None, policy=policy, clock=frozen_clock
        ),
        ticket_portal.change_ticket_status(
            session,
            ctx,
            number,
            TicketStatus.CANCELLED,
            note=None,
            policy=policy,
            clock=frozen_clock,
        ),
        ticket_portal.add_ticket_note(
            session, ctx, number, "ghi", policy=policy, clock=frozen_clock
        ),
    ]

    assert [r.decision.reason for r in results] == ["staff_only"] * 4
    ticket = session.scalars(select(Ticket)).one()
    assert (ticket.status, ticket.assignee_id, ticket.priority_confirmed) == ("new", None, False)
    assert not session.scalars(select(TicketEvent).where(TicketEvent.event_type != "created")).all()
    denied = session.scalars(select(AuditLog).where(AuditLog.outcome == "denied")).all()
    assert sorted(row.action for row in denied) == [
        "ticket.add_note",
        "ticket.change_status",
        "ticket.claim",
        "ticket.triage",
    ]
    assert all(row.rule_ids == ["SEC-03"] for row in denied)


def test_a_refusal_comes_before_not_found_so_staff_status_is_not_probed(
    session, people, ctx_of, frozen_clock
):
    result = ticket_portal.claim_ticket(
        session,
        ctx_of(people.bob),
        "INC-999999",
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )

    assert result.decision.reason == "staff_only"
    with pytest.raises(NotFoundError):
        ticket_portal.claim_ticket(
            session,
            ctx_of(people.dave),
            "INC-999999",
            policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        )


def test_the_desk_reads_refuse_an_employee(session, people, rc, ctx_of):
    number = number_of(rc, people)

    with pytest.raises(ForbiddenError):
        ticket_portal.queue(session, ctx_of(people.alice))
    with pytest.raises(ForbiddenError):
        ticket_portal.ticket_detail(session, ctx_of(people.alice), number)


def test_staff_actions_are_audited_with_the_ticket(session, people, rc, ctx_of, frozen_clock):
    number = number_of(rc, people)

    result = ticket_portal.claim_ticket(
        session, ctx_of(people.dave), number, policy=PolicyEngine(frozen_clock), clock=frozen_clock
    )

    assert result.ok
    row = session.scalars(select(AuditLog).where(AuditLog.action == "ticket.claim")).one()
    assert row.outcome == "success"
    assert row.actor_id == people.dave.id
    assert row.details["ticket_number"] == number
