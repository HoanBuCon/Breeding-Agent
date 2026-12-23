"""VD-007, VD-008: a catalogue request behind a ticket that resolved for lack of a reply."""

from datetime import timedelta

import pytest
from access_rows import agent_login_ctx, conversation_for, portal_ctx
from catalog_rows import (
    assert_requests_in_sync,
    build_catalog_world,
    catalog_requests_of,
    ticket_of,
)
from sqlalchemy import select
from ticket_rows import events_of

from helpdesk.models.audit import AuditLog
from helpdesk.models.catalog import CatalogItem
from helpdesk.models.conversations import ConversationEvent
from helpdesk.models.enums import CatalogRequestStatus, TicketStatus
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.desk import desk_actions, requester_view, ticket_lifecycle
from helpdesk.services.requests import catalog
from helpdesk.services.tickets import transitions

S = TicketStatus
C = CatalogRequestStatus
SYSTEM = ActionContext(channel="system")
NAME = "Trình nén 7-Zip"
WHY = "Cần để làm việc."


@pytest.fixture
def world(owner_session):
    return build_catalog_world(owner_session)


@pytest.fixture
def conversation(owner_session, world):
    return conversation_for(owner_session, world.alice)


def staff(world):
    return ActionContext(channel="portal", role="it_agent", actor_employee_id=world.carol.id)


def ask(session, clock, world, conversation, code="SW-FREE"):
    result = catalog.request_item(
        session,
        agent_login_ctx(world.alice, conversation),
        item_code=code,
        justification=WHY,
        policy=PolicyEngine(clock),
        clock=clock,
    )
    session.commit()
    return result


def resolve_for_no_reply(session, clock, world, conversation):
    ask(session, clock, world, conversation)
    (request,) = catalog_requests_of(session)
    ticket = ticket_of(session, request)
    for status in (S.IN_PROGRESS, S.PENDING_USER):
        transitions.change_status(session, staff(world), ticket, status, clock=clock)
    clock.advance(timedelta(days=10))
    result = ticket_lifecycle.resolve_unanswered_tickets(
        session, SYSTEM, policy=PolicyEngine(clock), clock=clock
    )
    assert result.data["resolved"] == [ticket.number]
    session.commit()
    return ticket


def reopen(session, clock, world, ticket):
    result = ticket_lifecycle.reopen_ticket(
        session,
        portal_ctx(world.alice),
        ticket.number,
        "Vẫn cần",
        policy=PolicyEngine(clock),
        clock=clock,
    )
    assert result.ok
    session.commit()


def status_of_first_request(session) -> str:
    return catalog_requests_of(session)[0].status


def test_the_requester_is_told_which_item_was_cancelled(session, frozen_clock, world, conversation):
    ticket = resolve_for_no_reply(session, frozen_clock, world, conversation)

    seen = requester_view.my_ticket_detail(
        session, portal_ctx(world.alice), ticket.number, clock=frozen_clock
    )
    (note,) = [e["payload"]["public_note"] for e in seen["events"] if "public_note" in e["payload"]]
    assert note.startswith(ticket_lifecycle.NO_REPLY_NOTE)
    assert NAME in note and "bị hủy" in note
    told = session.scalars(select(ConversationEvent).order_by(ConversationEvent.id)).all()
    assert told[-1].payload["to_status"] == "resolved"
    assert told[-1].payload["note"] == note


def test_reopening_puts_the_request_back_in_the_queue(session, frozen_clock, world, conversation):
    ticket = resolve_for_no_reply(session, frozen_clock, world, conversation)

    reopen(session, frozen_clock, world, ticket)

    assert status_of_first_request(session) == C.QUEUED.value
    assert_requests_in_sync(session)
    (request,) = catalog_requests_of(session)
    done = catalog.complete_request(
        session, staff(world), request.id, policy=PolicyEngine(frozen_clock), clock=frozen_clock
    )
    assert done.data["request_status"] == C.FULFILLED.value


def test_reopening_from_the_desk_restores_it_too(session, frozen_clock, world, conversation):
    ticket = resolve_for_no_reply(session, frozen_clock, world, conversation)

    result = desk_actions.change_ticket_status(
        session,
        staff(world),
        ticket.number,
        S.TRIAGED,
        note=None,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )

    assert result.ok
    assert status_of_first_request(session) == C.QUEUED.value


def test_a_resolution_by_it_after_the_automatic_one_restores_nothing(
    session, frozen_clock, world, conversation
):
    ticket = resolve_for_no_reply(session, frozen_clock, world, conversation)
    for status in (S.TRIAGED, S.IN_PROGRESS, S.RESOLVED):  # bypasses the restore hooks
        transitions.change_status(session, staff(world), ticket, status, clock=frozen_clock)
    session.commit()

    reopen(session, frozen_clock, world, ticket)

    assert status_of_first_request(session) == C.CANCELLED.value


def test_no_second_open_request_of_the_same_item_appears(
    session, frozen_clock, world, conversation, owner_session
):
    ticket = resolve_for_no_reply(session, frozen_clock, world, conversation)
    ask(session, frozen_clock, world, conversation_for(owner_session, world.alice, "c-2"))

    reopen(session, frozen_clock, world, ticket)

    statuses = [r.status for r in catalog_requests_of(session)]
    assert statuses == [C.CANCELLED.value, C.QUEUED.value]
    (comment,) = events_of(session, ticket, "comment")
    assert "không được khôi phục" in comment.payload["text"]


def test_an_item_banned_in_the_meantime_is_not_restored(
    session, frozen_clock, world, conversation, owner_session
):
    ticket = resolve_for_no_reply(session, frozen_clock, world, conversation)
    owner_session.get_one(CatalogItem, world.items["SW-FREE"].id).policy = "banned"
    owner_session.commit()

    reopen(session, frozen_clock, world, ticket)

    assert status_of_first_request(session) == C.CANCELLED.value
    denied = session.scalars(select(AuditLog).where(AuditLog.outcome == "denied")).one()
    assert denied.ticket_id == ticket.id


def test_a_ticket_without_a_request_keeps_the_plain_note(
    session, frozen_clock, world, conversation
):
    ask(session, frozen_clock, world, conversation)
    (request,) = catalog_requests_of(session)
    ticket = ticket_of(session, request)
    catalog.complete_request(
        session,
        staff(world),
        request.id,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )
    for status in (S.TRIAGED, S.IN_PROGRESS, S.PENDING_USER):
        transitions.change_status(session, staff(world), ticket, status, clock=frozen_clock)
    frozen_clock.advance(timedelta(days=10))

    ticket_lifecycle.resolve_unanswered_tickets(
        session, SYSTEM, policy=PolicyEngine(frozen_clock), clock=frozen_clock
    )

    last = events_of(session, ticket, "status_changed")[-1]
    assert last.payload["public_note"] == ticket_lifecycle.NO_REPLY_NOTE
    assert status_of_first_request(session) == C.FULFILLED.value
