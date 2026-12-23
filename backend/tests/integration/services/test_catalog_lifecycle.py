from datetime import timedelta

import pytest
from access_rows import agent_login_ctx, approvals_of, conversation_for, portal_ctx
from catalog_rows import (
    assert_requests_in_sync,
    build_catalog_world,
    catalog_requests_of,
    ticket_of,
)
from sqlalchemy import select
from ticket_rows import events_of

from helpdesk.core.errors import DomainError
from helpdesk.models.audit import AuditLog
from helpdesk.models.catalog import CatalogItem
from helpdesk.models.conversations import ConversationEvent
from helpdesk.models.enums import TicketStatus
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.desk import ticket_lifecycle
from helpdesk.services.requests import approvals, catalog
from helpdesk.services.tickets import transitions

WHY = "Cần để làm việc với khách hàng."


@pytest.fixture
def setup(owner_session):
    world = build_catalog_world(owner_session)
    conversation = conversation_for(owner_session, world.alice)
    return world, conversation


def ask(session, clock, world, conversation, code):
    return catalog.request_item(
        session,
        agent_login_ctx(world.alice, conversation),
        item_code=code,
        justification=WHY,
        policy=PolicyEngine(clock),
        clock=clock,
    )


def decide(session, clock, approval, who, *, approve=True):
    return approvals.decide(
        session,
        portal_ctx(who),
        approval.id,
        approve=approve,
        note=None if approve else "Không phù hợp.",
        policy=PolicyEngine(clock),
        clock=clock,
    )


def pending_paid(setup, session, clock, code="SW-PAID"):
    world, conversation = setup
    ask(session, clock, world, conversation, code)
    (approval,) = approvals_of(session)
    return world, conversation, approval


def only_request(session):
    (request,) = catalog_requests_of(session)
    return request


def test_an_approved_request_is_queued_for_l1(setup, session, frozen_clock):
    world, _, approval = pending_paid(setup, session, frozen_clock)

    result = decide(session, frozen_clock, approval, world.bob)

    assert result.ok
    assert result.data["approval_status"] == "executed"
    request = only_request(session)
    assert request.status == "queued"
    ticket = ticket_of(session, request)
    assert (ticket.status, ticket.assigned_group) == ("triaged", "L1")
    assert_requests_in_sync(session)


def test_the_requester_is_told_in_the_conversation_what_was_approved(setup, session, frozen_clock):
    world, conversation, approval = pending_paid(setup, session, frozen_clock)

    decide(session, frozen_clock, approval, world.bob)

    (event,) = session.scalars(
        select(ConversationEvent).where(ConversationEvent.conversation_id == conversation.id)
    )
    assert event.payload["outcome"] == "executed"
    assert "chưa hoàn tất" in event.payload["note"]
    assert (event.payload["item_code"], event.payload["item_name"]) == (
        "SW-PAID",
        "Adobe Photoshop",
    )


def test_a_rejected_request_ends_with_its_ticket_and_can_be_asked_again(
    setup, session, frozen_clock
):
    world, conversation, approval = pending_paid(setup, session, frozen_clock)

    decide(session, frozen_clock, approval, world.bob, approve=False)

    request = only_request(session)
    assert (request.status, ticket_of(session, request).status) == ("rejected", "rejected")
    assert_requests_in_sync(session)
    again = ask(session, frozen_clock, world, conversation, "SW-PAID")
    assert again.data["result"] == "pending_approval"
    assert len(catalog_requests_of(session)) == 2
    assert_requests_in_sync(session)


def test_only_the_assigned_approver_may_decide(setup, session, frozen_clock):
    world, _, approval = pending_paid(setup, session, frozen_clock)

    result = decide(session, frozen_clock, approval, world.access.director)

    assert (result.decision.outcome, result.decision.reason) == ("denied", "actor_not_approver")
    assert only_request(session).status == "pending_approval"


def test_the_requester_cannot_approve_their_own_request(setup, session, frozen_clock):
    world, _, approval = pending_paid(setup, session, frozen_clock)

    result = decide(session, frozen_clock, approval, world.alice)

    assert (result.decision.outcome, result.decision.reason) == ("denied", "self_approval")
    assert only_request(session).status == "pending_approval"


def test_a_request_nobody_decided_in_seven_days_is_cancelled_when_asked_again(
    setup, session, frozen_clock
):
    world, conversation, old = pending_paid(setup, session, frozen_clock)
    frozen_clock.advance(timedelta(days=8))

    again = ask(session, frozen_clock, world, conversation, "SW-PAID")

    assert again.data["result"] == "pending_approval"
    first, second = catalog_requests_of(session)
    assert (first.status, ticket_of(session, first).status) == ("cancelled", "cancelled")
    assert second.status == "pending_approval"
    assert approvals_of(session)[0].id == old.id and approvals_of(session)[0].status == "expired"
    assert_requests_in_sync(session)


def test_an_item_banned_after_the_request_is_not_delivered(
    setup, owner_session, session, frozen_clock
):
    world, _, approval = pending_paid(setup, session, frozen_clock)
    owner_session.get_one(CatalogItem, world.items["SW-PAID"].id).policy = "banned"
    owner_session.commit()

    result = decide(session, frozen_clock, approval, world.bob)

    assert result.data["approval_status"] == "execution_failed"
    assert result.data["ticket_status"] == "triaged"
    request = only_request(session)
    assert request.status == "queued"
    assert_requests_in_sync(session)
    (denial,) = session.scalars(
        select(AuditLog).where(AuditLog.action == "approval.execute", AuditLog.outcome == "denied")
    )
    assert denial.details["reason"] == "item_banned"


def test_the_requester_cancels_a_request_waiting_for_approval(setup, session, frozen_clock):
    world, _, approval = pending_paid(setup, session, frozen_clock)

    result = catalog.cancel_request(
        session,
        portal_ctx(world.alice),
        only_request(session).id,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )

    assert result.ok
    request = only_request(session)
    assert (request.status, ticket_of(session, request).status) == ("cancelled", "cancelled")
    (closed,) = approvals_of(session)
    assert (closed.status, closed.decision_note) == ("expired", "withdrawn_by_requester")
    assert_requests_in_sync(session)
    late = decide(session, frozen_clock, approval, world.bob)
    assert (late.decision.outcome, late.decision.reason) == ("denied", "approval_not_pending")


def test_the_requester_cancels_a_queued_request(setup, session, frozen_clock):
    world, conversation = setup
    ask(session, frozen_clock, world, conversation, "SW-FREE")

    catalog.cancel_request(
        session,
        portal_ctx(world.alice),
        only_request(session).id,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )

    request = only_request(session)
    assert (request.status, ticket_of(session, request).status) == ("cancelled", "cancelled")
    assert_requests_in_sync(session)
    assert ask(session, frozen_clock, world, conversation, "SW-FREE").data["result"] == "queued"


def test_nobody_but_the_requester_cancels_a_request(setup, session, frozen_clock):
    world, conversation = setup
    ask(session, frozen_clock, world, conversation, "SW-FREE")

    with pytest.raises(DomainError) as error:
        catalog.cancel_request(
            session,
            portal_ctx(world.bob),
            only_request(session).id,
            policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        )

    assert error.value.code == "catalog_request_not_found"
    assert only_request(session).status == "queued"


def complete(session, clock, who, request):
    return catalog.complete_request(
        session, portal_ctx(who), request.id, policy=PolicyEngine(clock), clock=clock
    )


def test_it_staff_deliver_a_queued_request(setup, session, frozen_clock):
    world, conversation = setup
    ask(session, frozen_clock, world, conversation, "SW-FREE")

    result = complete(session, frozen_clock, world.carol, only_request(session))

    assert result.ok
    request = only_request(session)
    assert (request.status, ticket_of(session, request).status) == ("fulfilled", "resolved")
    assert [
        e.payload["to"] for e in events_of(session, ticket_of(session, request), "status_changed")
    ] == [
        "triaged",
        "in_progress",
        "resolved",
    ]
    assert_requests_in_sync(session)


def test_an_approved_request_is_delivered_after_the_approval(setup, session, frozen_clock):
    world, _, approval = pending_paid(setup, session, frozen_clock, "HW-MON-24")
    decide(session, frozen_clock, approval, world.carol)

    complete(session, frozen_clock, world.carol, only_request(session))

    request = only_request(session)
    assert (request.status, ticket_of(session, request).status) == ("fulfilled", "resolved")
    assert_requests_in_sync(session)


def test_only_it_staff_may_deliver(setup, session, frozen_clock):
    world, conversation = setup
    ask(session, frozen_clock, world, conversation, "SW-FREE")

    with pytest.raises(DomainError) as error:
        complete(session, frozen_clock, world.bob, only_request(session))

    assert error.value.code == "not_staff"
    assert only_request(session).status == "queued"


def test_a_request_that_is_not_queued_cannot_be_delivered(setup, session, frozen_clock):
    world, _, _ = pending_paid(setup, session, frozen_clock)

    with pytest.raises(DomainError) as error:
        complete(session, frozen_clock, world.carol, only_request(session))

    assert error.value.code == "catalog_request_not_queued"


def test_a_delivered_request_cannot_be_cancelled(setup, session, frozen_clock):
    world, conversation = setup
    ask(session, frozen_clock, world, conversation, "SW-FREE")
    complete(session, frozen_clock, world.carol, only_request(session))

    with pytest.raises(DomainError) as error:
        catalog.cancel_request(
            session,
            portal_ctx(world.alice),
            only_request(session).id,
            policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        )

    assert error.value.code == "catalog_request_not_cancellable"
    assert only_request(session).status == "fulfilled"


def test_a_queued_request_is_cancelled_when_its_ticket_resolves_for_no_reply(
    setup, session, frozen_clock
):
    world, conversation = setup
    ask(session, frozen_clock, world, conversation, "SW-FREE")
    ticket = ticket_of(session, only_request(session))
    staff = portal_ctx(world.carol)
    for step in (TicketStatus.IN_PROGRESS, TicketStatus.PENDING_USER):
        transitions.change_status(session, staff, ticket, step, clock=frozen_clock)
    frozen_clock.advance(timedelta(days=14))

    result = ticket_lifecycle.resolve_unanswered_tickets(
        session,
        ActionContext(channel="system"),
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )

    assert result.data["resolved"] == [ticket.number]
    assert only_request(session).status == "cancelled"
    assert_requests_in_sync(session)
    ticket_lifecycle.reopen_ticket(
        session,
        agent_login_ctx(world.alice, conversation),
        ticket.number,
        "Tôi vẫn cần phần mềm này.",
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )
    assert ticket_of(session, only_request(session)).status == "triaged"
    assert_requests_in_sync(session)
