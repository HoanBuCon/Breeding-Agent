"""FR-TKT-02: the requester cancels their own ticket while nobody works on it yet."""

import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from access_rows import (
    agent_login_ctx,
    approvals_of,
    build_access_world,
    conversation_for,
    portal_ctx,
)
from catalog_rows import (
    assert_requests_in_sync,
    build_catalog_world,
    catalog_requests_of,
    ticket_of,
)
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from ticket_rows import all_tickets, events_of, incident_draft, logged_in_ctx

from helpdesk.core.errors import DomainError, NotFoundError
from helpdesk.models.audit import AuditLog
from helpdesk.models.conversations import ConversationEvent
from helpdesk.models.enums import TicketStatus
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import (
    access,
    approvals,
    catalog,
    ticket_lifecycle,
    ticket_portal,
    tickets,
)

WHY = "Cần để làm việc với khách hàng."


@pytest.fixture
def aw(owner_session):
    return build_access_world(owner_session)


def cancel(session, clock, who, number):
    return ticket_lifecycle.cancel_ticket(
        session, portal_ctx(who), number, policy=PolicyEngine(clock), clock=clock
    )


def decide(session, clock, approval, who):
    return approvals.decide(
        session,
        portal_ctx(who),
        approval.id,
        approve=True,
        note=None,
        policy=PolicyEngine(clock),
        clock=clock,
    )


def ticket_in(session, clock, employee, *path):
    """A ticket of ``employee`` moved along ``path`` from ``new``."""
    ctx = logged_in_ctx(employee.id, None)
    ticket, _ = tickets.open_ticket(session, ctx, incident_draft(), clock=clock)
    staff = ActionContext(channel="system")
    for status in path:
        tickets.change_status(session, staff, ticket, status, clock=clock)
    session.commit()
    return ticket


def ask_access(session, clock, aw, conversation):
    access.request_access(
        session,
        agent_login_ctx(aw.alice, conversation),
        resource_code="KD-HOPDONG",
        justification=WHY,
        policy=PolicyEngine(clock),
        clock=clock,
    )
    session.commit()
    (approval,) = approvals_of(session)
    (ticket,) = all_tickets(session)
    return approval, ticket


@pytest.mark.parametrize("path", [(), (TicketStatus.TRIAGED,)])
def test_a_ticket_nobody_works_on_is_cancelled(aw, session, frozen_clock, path):
    ticket = ticket_in(session, frozen_clock, aw.alice, *path)

    result = cancel(session, frozen_clock, aw.alice, ticket.number)

    assert result.data["status"] == "cancelled"
    (row,) = session.scalars(select(AuditLog).where(AuditLog.action == "ticket.cancel"))
    assert (row.outcome, row.actor_id, row.ticket_id) == ("success", aw.alice.id, ticket.id)


_WORKED_ON = [
    (TicketStatus.TRIAGED, TicketStatus.IN_PROGRESS),
    (TicketStatus.TRIAGED, TicketStatus.IN_PROGRESS, TicketStatus.PENDING_USER),
    (TicketStatus.TRIAGED, TicketStatus.IN_PROGRESS, TicketStatus.RESOLVED),
    (TicketStatus.CANCELLED,),
]


@pytest.mark.parametrize("path", _WORKED_ON)
def test_other_states_refuse_and_say_what_to_do(aw, session, frozen_clock, path):
    ticket = ticket_in(session, frozen_clock, aw.alice, *path)
    before = ticket.status

    with pytest.raises(DomainError) as error:
        cancel(session, frozen_clock, aw.alice, ticket.number)

    assert error.value.code == "ticket_not_cancellable"
    assert error.value.message == ticket_lifecycle.CANCEL_REFUSALS[TicketStatus(before)]
    session.expire_all()
    assert ticket.status == before


@pytest.mark.parametrize("who", ["bob", "nobody"])
def test_someone_elses_ticket_is_not_found(aw, session, frozen_clock, who):
    ticket = ticket_in(session, frozen_clock, aw.alice)
    ctx = portal_ctx(aw.bob) if who == "bob" else ActionContext(channel="portal")

    with pytest.raises(NotFoundError):
        ticket_lifecycle.cancel_ticket(
            session,
            ctx,
            ticket.number,
            policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        )

    session.expire_all()
    assert ticket.status == "new"


def test_cancelling_withdraws_the_pending_access_approval(aw, session, frozen_clock):
    conversation = conversation_for(session, aw.alice)
    approval, ticket = ask_access(session, frozen_clock, aw, conversation)

    cancel(session, frozen_clock, aw.alice, ticket.number)
    session.commit()

    (closed,) = approvals_of(session)
    assert (closed.status, closed.decision_note) == ("expired", "withdrawn_by_requester")
    assert all_tickets(session)[0].status == "cancelled"
    assert approvals.count_pending_for(session, portal_ctx(aw.owner)) == 0
    late = decide(session, frozen_clock, approval, aw.owner)
    assert (late.decision.outcome, late.decision.reason) == ("denied", "approval_not_pending")
    (event,) = session.scalars(select(ConversationEvent))
    assert event.payload["to_status"] == "cancelled"


@pytest.mark.parametrize("code", ["SW-PAID", "SW-FREE"])
def test_cancelling_a_catalog_ticket_cancels_its_request(
    owner_session, session, frozen_clock, code
):
    world = build_catalog_world(owner_session)
    conversation = conversation_for(owner_session, world.alice)
    catalog.request_item(
        session,
        agent_login_ctx(world.alice, conversation),
        item_code=code,
        justification=WHY,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )
    (request,) = catalog_requests_of(session)
    number = ticket_of(session, request).number

    cancel(session, frozen_clock, world.alice, number)

    (request,) = catalog_requests_of(session)
    assert (request.status, ticket_of(session, request).status) == ("cancelled", "cancelled")
    assert all(row.status != "pending" for row in approvals_of(session))
    assert_requests_in_sync(session)


def test_a_reopened_delivered_item_cancels_only_the_ticket(owner_session, session, frozen_clock):
    world = build_catalog_world(owner_session)
    conversation = conversation_for(owner_session, world.alice)
    catalog.request_item(
        session,
        agent_login_ctx(world.alice, conversation),
        item_code="SW-FREE",
        justification=WHY,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )
    (request,) = catalog_requests_of(session)
    catalog.complete_request(
        session,
        portal_ctx(world.carol),
        request.id,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )
    number = ticket_of(session, request).number
    ticket_lifecycle.reopen_ticket(
        session,
        portal_ctx(world.alice),
        number,
        "Chưa cài được.",
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )

    cancel(session, frozen_clock, world.alice, number)

    (request,) = catalog_requests_of(session)
    assert (request.status, ticket_of(session, request).status) == ("fulfilled", "cancelled")


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ((TicketStatus.CANCELLED,), "cancelled"),
        ((TicketStatus.IN_PROGRESS, TicketStatus.RESOLVED), "fulfilled"),
    ],
)
def test_a_catalog_request_follows_the_ticket_it_moves_on_the_desk(
    owner_session, session, frozen_clock, path, expected
):
    world = build_catalog_world(owner_session)
    catalog.request_item(
        session,
        agent_login_ctx(world.alice, conversation_for(owner_session, world.alice)),
        item_code="SW-FREE",
        justification=WHY,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )
    (request,) = catalog_requests_of(session)
    number = ticket_of(session, request).number

    for status in path:
        ticket_portal.change_ticket_status(
            session,
            portal_ctx(world.carol),
            number,
            status,
            note=None,
            policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        )

    (request,) = catalog_requests_of(session)
    assert request.status == expected
    assert_requests_in_sync(session)


def _wait_until_blocked(session):
    query = text(
        "SELECT count(*) FROM pg_stat_activity "
        "WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if session.execute(query).scalar_one():
            return
        session.rollback()
        time.sleep(0.02)
    raise AssertionError("the second transaction never waited for a lock")


def test_a_cancel_racing_the_approver_waits_without_deadlock(
    aw, owner_session, app_engine, frozen_clock
):
    # Committed for real: the two transactions below run on their own connections.
    conversation = conversation_for(owner_session, aw.alice)
    approval, ticket = ask_access(owner_session, frozen_clock, aw, conversation)
    number = ticket.number

    def cancel_in_its_own_transaction():
        with Session(app_engine) as db:
            try:
                cancel(db, frozen_clock, aw.alice, number)
            except DomainError as error:
                return error.code
            db.commit()
            return "cancelled"

    with (
        Session(app_engine) as approver,
        Session(app_engine) as observer,
        ThreadPoolExecutor(1) as pool,
    ):
        # The approver is inside decide: it holds the approval row and not yet the ticket.
        approvals.lock_request_of_ticket(approver, ticket.id)
        waiting = pool.submit(cancel_in_its_own_transaction)
        _wait_until_blocked(observer)
        decided = decide(approver, frozen_clock, approval, aw.owner)
        approver.commit()
        outcome = waiting.result(timeout=30)

    assert decided.data["approval_status"] == "executed"
    assert outcome == "ticket_not_cancellable"
    owner_session.expire_all()
    assert all_tickets(owner_session)[0].status == "resolved"


def test_the_history_shows_the_cancellation(aw, session, frozen_clock):
    ticket = ticket_in(session, frozen_clock, aw.alice)

    cancel(session, frozen_clock, aw.alice, ticket.number)

    changed = [e for e in events_of(session, ticket) if e.event_type == "status_changed"]
    assert changed[-1].payload["to"] == "cancelled"
    assert changed[-1].actor_id == aw.alice.id


def test_marking_a_catalog_ticket_as_duplicate_ends_its_request(
    owner_session, session, frozen_clock
):
    world = build_catalog_world(owner_session)
    for person, code in ((world.alice, "SW-FREE"), (world.bob, "SW-FREE")):
        catalog.request_item(
            session,
            agent_login_ctx(person, conversation_for(owner_session, person, f"d-{person.code}")),
            item_code=code,
            justification=WHY,
            policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        )
    parent, child = (ticket_of(session, r).number for r in catalog_requests_of(session))

    ticket_portal.link_duplicate(
        session,
        portal_ctx(world.carol),
        child,
        parent,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )

    assert [r.status for r in catalog_requests_of(session)] == ["queued", "cancelled"]
    assert_requests_in_sync(session)
