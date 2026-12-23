"""FR-TKT-09: IT closes a ticket as a duplicate of an open one."""

import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from company_rows import add_conversation, build_world
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from ticket_rows import events_of, incident_draft, logged_in_ctx

from helpdesk.core.errors import DomainError, NotFoundError
from helpdesk.models.audit import AuditLog
from helpdesk.models.conversations import ConversationEvent
from helpdesk.models.enums import TicketStatus
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import ticket_portal, tickets

S = TicketStatus
STAFF = ActionContext(channel="portal", role="it_agent", actor_employee_id=1, source_key="s")


@pytest.fixture
def world(owner_session):
    return build_world(owner_session, locked=False)


@pytest.fixture
def make(owner_session, session, frozen_clock, world):
    def make(requester=None, *path, status=S.NEW):
        conversation = add_conversation(owner_session, f"c-{len(made)}")  # one ticket per intake
        ticket, _ = tickets.open_ticket(
            session,
            logged_in_ctx((requester or world.alice).id, conversation.id),
            incident_draft(subject=f"Máy in kẹt giấy {len(made)}"),
            clock=frozen_clock,
            status=status,
        )
        for step in path:
            tickets.change_status(session, STAFF, ticket, step, clock=frozen_clock)
        made.append(ticket)
        return ticket

    made: list = []
    return make


def link(session, clock, child, parent, ctx=STAFF):
    return ticket_portal.link_duplicate(
        session, ctx, child.number, parent.number, policy=PolicyEngine(clock), clock=clock
    )


def refused(session, clock, child, parent) -> str:
    with pytest.raises((DomainError, NotFoundError)) as error:
        link(session, clock, child, parent)
    return error.value.code


def test_the_duplicate_is_cancelled_linked_and_recorded(make, session, frozen_clock):
    parent, child = make(), make(None, S.TRIAGED, S.IN_PROGRESS, S.PENDING_USER)

    result = link(session, frozen_clock, child, parent)

    assert result.ok
    assert (child.status, child.parent_ticket_id, parent.status) == ("cancelled", parent.id, "new")
    (on_child,) = events_of(session, child, "linked")
    assert on_child.payload == {"parent_number": parent.number}
    (on_parent,) = events_of(session, parent, "linked")
    assert on_parent.payload == {"duplicate_number": child.number}
    row = session.scalars(select(AuditLog).where(AuditLog.action == "ticket.link_duplicate")).one()
    assert (row.outcome, row.ticket_id) == ("success", child.id)
    assert row.details["parent_number"] == parent.number
    detail = ticket_portal.ticket_detail(session, STAFF, child.number, clock=frozen_clock)
    assert (detail["parent_number"], detail["duplicate_numbers"]) == (parent.number, [])
    detail = ticket_portal.ticket_detail(session, STAFF, parent.number, clock=frozen_clock)
    assert (detail["parent_number"], detail["duplicate_numbers"]) == (None, [child.number])


def test_an_employee_is_denied_and_audited(make, session, frozen_clock, world):
    parent, child = make(), make()

    result = link(
        session,
        frozen_clock,
        child,
        parent,
        ctx=ActionContext(
            channel="portal", role="employee", actor_employee_id=world.alice.id, source_key="s"
        ),
    )

    assert result.decision.outcome == "denied"
    assert (child.status, child.parent_ticket_id) == ("new", None)
    row = session.scalars(select(AuditLog).where(AuditLog.action == "ticket.link_duplicate")).one()
    assert row.outcome == "denied"


def test_a_ticket_is_not_its_own_duplicate_and_the_parent_must_exist(make, session, frozen_clock):
    child = make()

    assert refused(session, frozen_clock, child, child) == "invalid_parent_ticket"
    with pytest.raises(NotFoundError):
        ticket_portal.link_duplicate(
            session,
            STAFF,
            child.number,
            "TK-999999",
            policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        )


def test_duplicates_do_not_chain(make, session, frozen_clock):
    root, middle, leaf, other = make(), make(), make(), make()
    link(session, frozen_clock, middle, root)

    assert refused(session, frozen_clock, leaf, middle) == "parent_is_duplicate"
    assert refused(session, frozen_clock, root, other) == "ticket_has_duplicates"
    assert (leaf.status, root.status) == ("new", "new")


def test_the_parent_must_still_be_open(make, session, frozen_clock):
    parent, child = make(None, S.TRIAGED, S.IN_PROGRESS, S.RESOLVED), make()

    assert refused(session, frozen_clock, child, parent) == "parent_ticket_not_open"
    assert child.status == "new"


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (S.PENDING_APPROVAL, "ticket_awaiting_approval"),
        (S.RESOLVED, "invalid_ticket_transition"),
    ],
)
def test_only_a_ticket_it_may_cancel_becomes_a_duplicate(make, session, frozen_clock, status, code):
    parent, child = make(), make(status=status)

    assert refused(session, frozen_clock, child, parent) == code


@pytest.mark.parametrize("same_requester", [True, False])
def test_the_requester_learns_the_parent_number_only_of_their_own_ticket(
    make, session, frozen_clock, world, same_requester
):
    parent = make(world.alice if same_requester else world.bob)
    child = make(world.alice)
    link(session, frozen_clock, child, parent)

    owner = ActionContext(channel="portal", actor_employee_id=world.alice.id, source_key="s")
    mine = ticket_portal.my_ticket_detail(session, owner, child.number, clock=frozen_clock)

    assert mine["duplicate_of"] == (parent.number if same_requester else None)
    assert ticket_portal.DUPLICATE_NOTE in [e["payload"].get("public_note") for e in mine["events"]]
    assert "linked" not in [e["event_type"] for e in mine["events"]]
    told = [e["payload"] for e in mine["events"]]
    told += [e.payload for e in session.scalars(select(ConversationEvent))]
    assert parent.number not in str(told)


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


def test_two_links_at_once_do_not_build_a_chain(owner_session, app_engine, frozen_clock, world):
    numbers = []
    for index in range(3):
        ticket, _ = tickets.open_ticket(
            owner_session,
            logged_in_ctx(world.alice.id, add_conversation(owner_session, f"r-{index}").id),
            incident_draft(),
            clock=frozen_clock,
        )
        numbers.append(ticket.number)
    owner_session.commit()  # the two links below run on their own connections
    first, second, third = numbers

    def link_numbers(db, child, parent):
        return ticket_portal.link_duplicate(
            db, STAFF, child, parent, policy=PolicyEngine(frozen_clock), clock=frozen_clock
        )

    def first_under_second():
        with Session(app_engine) as db:
            try:
                link_numbers(db, first, second)
            except DomainError as error:
                return error.code
            db.commit()
            return "linked"

    with (
        Session(app_engine) as holder,
        Session(app_engine) as observer,
        ThreadPoolExecutor(1) as pool,
    ):
        link_numbers(holder, second, third)  # not committed yet
        waiting = pool.submit(first_under_second)
        _wait_until_blocked(observer)
        holder.commit()
        outcome = waiting.result(timeout=30)

    assert outcome == "parent_is_duplicate"
