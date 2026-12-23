"""FR-TKT-02: IT hands an open ticket to another group."""

import pytest
from company_rows import add_conversation, build_world
from sqlalchemy import select
from ticket_rows import events_of, incident_draft, logged_in_ctx

from helpdesk.core.errors import DomainError
from helpdesk.models.audit import AuditLog
from helpdesk.models.enums import AssignedGroup, TicketStatus
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.desk import desk_actions
from helpdesk.services.tickets import filing

STAFF = ActionContext(channel="portal", role="it_agent", actor_employee_id=1, source_key="s")


@pytest.fixture
def world(owner_session):
    return build_world(owner_session, locked=False)


@pytest.fixture
def ticket(owner_session, session, frozen_clock, world):
    ticket, _ = filing.open_ticket(
        session,
        logged_in_ctx(world.alice.id, add_conversation(owner_session).id),
        incident_draft(),
        clock=frozen_clock,
    )
    ticket.assigned_group = "L1"
    session.flush()
    return ticket


def move(session, clock, ticket, group=AssignedGroup.L2_NETWORK, reason="Lỗi mạng", ctx=STAFF):
    return desk_actions.change_group(
        session, ctx, ticket.number, group, reason, policy=PolicyEngine(clock), clock=clock
    )


def audits(session):
    return list(session.scalars(select(AuditLog).where(AuditLog.action == "ticket.change_group")))


def test_the_ticket_changes_group_and_loses_its_assignee(ticket, session, frozen_clock, world):
    ticket.assignee_id = 1
    session.flush()

    result = move(session, frozen_clock, ticket)

    assert result.ok
    assert (ticket.assigned_group, ticket.assignee_id) == ("L2_NETWORK", None)
    assert ticket.escalated
    (event,) = events_of(session, ticket, "assigned")
    assert event.payload == {"from_group": "L1", "to_group": "L2_NETWORK", "reason": "Lỗi mạng"}
    (row,) = audits(session)
    assert (row.outcome, row.details["to_group"]) == ("success", "L2_NETWORK")


def test_an_employee_is_denied(ticket, session, frozen_clock, world):
    ctx = ActionContext(
        channel="portal", role="employee", actor_employee_id=world.alice.id, source_key="s"
    )

    assert move(session, frozen_clock, ticket, ctx=ctx).decision.outcome == "denied"
    assert ticket.assigned_group == "L1"
    assert [row.outcome for row in audits(session)] == ["denied"]


@pytest.mark.parametrize(
    ("change", "kw", "code"),
    [
        ({}, {"reason": "  "}, "invalid_ticket_text"),
        ({}, {"group": AssignedGroup.L1}, "same_group"),
        ({"status": TicketStatus.RESOLVED.value}, {}, "ticket_not_open"),
        ({"assignee_id": 2}, {}, "already_assigned"),
    ],
)
def test_refusals_change_nothing(ticket, session, frozen_clock, world, change, kw, code):
    for field, value in change.items():
        setattr(ticket, field, value)
    session.flush()

    with pytest.raises(DomainError) as error:
        move(session, frozen_clock, ticket, **kw)

    assert error.value.code == code
    assert audits(session) == []
