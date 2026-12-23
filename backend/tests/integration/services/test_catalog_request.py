from datetime import timedelta

import pytest
from access_rows import agent_login_ctx, approvals_of, conversation_for
from catalog_rows import (
    assert_requests_in_sync,
    build_catalog_world,
    catalog_requests_of,
    ticket_of,
)
from sqlalchemy import select
from ticket_rows import agent_ctx, all_tickets

from helpdesk.core.errors import DomainError
from helpdesk.models.audit import AuditLog
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.requests import catalog

WHY = "Cần để làm việc với khách hàng."


@pytest.fixture
def setup(owner_session):
    world = build_catalog_world(owner_session)
    conversation = conversation_for(owner_session, world.alice)
    return world, conversation


def ask(session, clock, world, conversation, code, *, who=None, why=WHY):
    return catalog.request_item(
        session,
        agent_login_ctx(who or world.alice, conversation),
        item_code=code,
        justification=why,
        policy=PolicyEngine(clock),
        clock=clock,
    )


def audit_rows(session, action="catalog.request"):
    return list(session.scalars(select(AuditLog).where(AuditLog.action == action)))


def test_an_allowed_item_is_queued_for_l1_with_a_low_priority_ticket(setup, session, frozen_clock):
    world, conversation = setup

    result = ask(session, frozen_clock, world, conversation, "SW-FREE")

    assert result.ok
    assert result.data["result"] == "queued"
    (request,) = catalog_requests_of(session)
    assert (request.status, request.employee_id) == ("queued", world.alice.id)
    ticket = ticket_of(session, request)
    assert (ticket.type, ticket.service_code, ticket.status) == (
        "service_request",
        "SV-06",
        "triaged",
    )
    assert (ticket.priority, ticket.assigned_group) == ("P4", "L1")
    assert (ticket.category, ticket.subcategory) == ("software", "install_request")
    assert result.data["ticket_number"] == ticket.number
    assert approvals_of(session) == []
    assert_requests_in_sync(session)


def test_a_device_that_is_allowed_keeps_its_own_subcategory(setup, session, frozen_clock):
    world, conversation = setup

    ask(session, frozen_clock, world, conversation, "hw-headset")

    ticket = all_tickets(session)[0]
    assert (ticket.category, ticket.subcategory) == ("hardware", "peripheral")


def test_an_item_needing_approval_waits_for_the_head_of_the_department(
    setup, session, frozen_clock
):
    world, conversation = setup

    result = ask(session, frozen_clock, world, conversation, "SW-PAID")

    assert result.decision.outcome == "needs_approval"
    assert result.data["result"] == "pending_approval"
    assert result.data["approver_name"] == world.bob.full_name
    (request,) = catalog_requests_of(session)
    (approval,) = approvals_of(session)
    assert request.status == "pending_approval"
    assert approval.catalog_request_id == request.id
    assert approval.approver_id == world.bob.id
    assert approval.action_type == "fulfil_catalog_item"
    assert approval.action_params == {
        "beneficiary_employee_id": world.alice.id,
        "item_code": "SW-PAID",
    }
    ticket = ticket_of(session, request)
    assert (ticket.service_code, ticket.status, ticket.priority) == (
        "SV-07",
        "pending_approval",
        "P3",
    )
    assert result.data["approval_number"] == approval.number
    assert_requests_in_sync(session)


def test_a_device_goes_to_its_specialist_owner(setup, session, frozen_clock):
    world, conversation = setup

    result = ask(session, frozen_clock, world, conversation, "HW-MON-24")

    assert result.data["approver_name"] == world.carol.full_name
    assert approvals_of(session)[0].approver_id == world.carol.id


def test_a_department_head_asking_for_a_paid_item_is_approved_by_the_director(
    setup, owner_session, session, frozen_clock
):
    world, _ = setup
    conversation = conversation_for(owner_session, world.bob, "c-bob")

    result = ask(session, frozen_clock, world, conversation, "SW-PAID", who=world.bob)

    assert result.data["approver_name"] == world.access.director.full_name


def test_a_banned_item_is_refused_with_the_reason_and_leaves_nothing_behind(
    setup, session, frozen_clock
):
    world, conversation = setup

    result = ask(session, frozen_clock, world, conversation, "SW-BANNED")

    assert (result.decision.outcome, result.decision.reason) == ("denied", "item_banned")
    assert "Ghi chú của SW-BANNED." in result.decision.user_hint
    assert catalog_requests_of(session) == [] and all_tickets(session) == []
    (row,) = audit_rows(session)
    assert (row.outcome, row.rule_ids) == ("denied", ["BR-10"])


def test_an_item_that_is_not_in_the_catalog_is_refused_and_leaves_nothing_behind(
    setup, session, frozen_clock
):
    world, conversation = setup

    result = ask(session, frozen_clock, world, conversation, "SW-NOPE")

    assert (result.decision.outcome, result.decision.reason) == ("denied", "item_not_in_catalog")
    assert catalog_requests_of(session) == [] and all_tickets(session) == []
    assert [row.outcome for row in audit_rows(session)] == ["denied"]


def test_a_code_is_matched_ignoring_case_and_spaces(setup, session, frozen_clock):
    world, conversation = setup

    result = ask(session, frozen_clock, world, conversation, "  sw-free ")

    assert result.data["item_code"] == "SW-FREE"


def test_asking_again_for_a_queued_item_changes_nothing(setup, session, frozen_clock):
    world, conversation = setup
    first = ask(session, frozen_clock, world, conversation, "SW-FREE")

    again = ask(session, frozen_clock, world, conversation, "SW-FREE")

    assert again.data["result"] == "already_queued"
    assert again.data["ticket_number"] == first.data["ticket_number"]
    assert len(catalog_requests_of(session)) == 1 and len(all_tickets(session)) == 1


def test_asking_again_while_waiting_for_approval_does_not_duplicate(setup, session, frozen_clock):
    world, conversation = setup
    first = ask(session, frozen_clock, world, conversation, "SW-PAID")

    again = ask(session, frozen_clock, world, conversation, "SW-PAID")

    assert again.data["result"] == "already_pending"
    assert again.data["approval_number"] == first.data["approval_number"]
    assert len(catalog_requests_of(session)) == 1
    assert len(approvals_of(session)) == 1 and len(all_tickets(session)) == 1


def test_the_same_item_asked_from_another_conversation_is_still_one_request(
    setup, owner_session, session, frozen_clock
):
    world, conversation = setup
    ask(session, frozen_clock, world, conversation, "SW-PAID")
    other = conversation_for(owner_session, world.alice, "c-2")

    again = ask(session, frozen_clock, world, other, "SW-PAID")

    assert again.data["result"] == "already_pending"
    assert len(approvals_of(session)) == 1


def test_a_second_device_of_the_same_group_is_refused(setup, session, frozen_clock):
    world, conversation = setup
    ask(session, frozen_clock, world, conversation, "HW-MON-24")

    result = ask(session, frozen_clock, world, conversation, "HW-MON-27")

    assert (result.decision.outcome, result.decision.reason) == ("denied", "device_limit_reached")
    assert len(catalog_requests_of(session)) == 1


def test_devices_of_other_groups_are_not_limited_by_each_other(setup, session, frozen_clock):
    world, conversation = setup
    ask(session, frozen_clock, world, conversation, "HW-MON-24")

    other = conversation_for(session, world.alice, "c-2")
    result = ask(session, frozen_clock, world, other, "HW-HEADSET")

    assert result.data["result"] == "queued"


def test_a_cheap_device_is_limited_too(setup, session, frozen_clock):
    world, conversation = setup
    ask(session, frozen_clock, world, conversation, "HW-HEADSET")

    result = ask(session, frozen_clock, world, conversation, "HW-HEADSET-2")

    assert result.decision.reason == "device_limit_reached"


def test_the_limit_is_per_person(setup, owner_session, session, frozen_clock):
    world, conversation = setup
    ask(session, frozen_clock, world, conversation, "HW-HEADSET")
    bob_conversation = conversation_for(owner_session, world.bob, "c-bob")

    result = ask(session, frozen_clock, world, bob_conversation, "HW-HEADSET", who=world.bob)

    assert result.data["result"] == "queued"


def test_two_queued_items_of_the_same_service_in_one_conversation_get_a_ticket_each(
    setup, session, frozen_clock
):
    world, conversation = setup

    first = ask(session, frozen_clock, world, conversation, "SW-FREE")
    second = ask(session, frozen_clock, world, conversation, "HW-HEADSET")

    assert (first.data["result"], second.data["result"]) == ("queued", "queued")
    assert first.data["ticket_number"] != second.data["ticket_number"]
    assert len(catalog_requests_of(session)) == 2 and len(all_tickets(session)) == 2
    assert {t.service_code for t in all_tickets(session)} == {"SV-06"}


def test_two_items_needing_approval_in_one_conversation_get_an_approval_each(
    setup, session, frozen_clock
):
    world, conversation = setup

    first = ask(session, frozen_clock, world, conversation, "SW-PAID")
    second = ask(session, frozen_clock, world, conversation, "SW-PAID-2")

    assert (first.data["result"], second.data["result"]) == ("pending_approval", "pending_approval")
    assert first.data["approval_number"] != second.data["approval_number"]
    assert len(approvals_of(session)) == 2 and len(all_tickets(session)) == 2
    assert {t.service_code for t in all_tickets(session)} == {"SV-07"}


def test_asking_again_for_one_of_two_queued_items_does_not_add_a_ticket(
    setup, session, frozen_clock
):
    world, conversation = setup
    ask(session, frozen_clock, world, conversation, "SW-FREE")
    ask(session, frozen_clock, world, conversation, "HW-HEADSET")

    again = ask(session, frozen_clock, world, conversation, "SW-FREE")

    assert again.data["result"] == "already_queued"
    assert len(catalog_requests_of(session)) == 2 and len(all_tickets(session)) == 2


def test_a_disabled_account_cannot_request(setup, owner_session, session, frozen_clock):
    world, conversation = setup
    world.access.world.alice_account.status = "disabled"
    owner_session.commit()

    result = ask(session, frozen_clock, world, conversation, "SW-FREE")

    assert (result.decision.outcome, result.decision.reason) == ("denied", "account_disabled")
    assert catalog_requests_of(session) == []


def test_an_employee_who_left_cannot_request(setup, owner_session, session, frozen_clock):
    world, conversation = setup
    world.alice.employment_status = "terminated"
    owner_session.commit()

    result = ask(session, frozen_clock, world, conversation, "SW-FREE")

    assert result.decision.outcome == "denied"
    assert catalog_requests_of(session) == []


def test_nobody_logged_in_cannot_request(setup, session, frozen_clock):
    ctx = agent_ctx(conversation_id=None)

    result = catalog.request_item(
        session,
        ctx,
        item_code="SW-FREE",
        justification=WHY,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )

    assert (result.decision.outcome, result.decision.reason) == ("denied", "requester_unknown")
    assert [row.outcome for row in audit_rows(session)] == ["denied"]


@pytest.mark.parametrize("why", ["", "   ", "x" * 1001])
def test_a_missing_or_oversized_justification_is_refused(setup, session, frozen_clock, why):
    world, conversation = setup

    with pytest.raises(DomainError) as error:
        ask(session, frozen_clock, world, conversation, "SW-FREE", why=why)

    assert error.value.code == "invalid_justification"


def test_a_granted_request_is_audited_with_its_ticket(setup, session, frozen_clock):
    world, conversation = setup

    ask(session, frozen_clock, world, conversation, "SW-FREE")

    (row,) = audit_rows(session)
    assert (row.outcome, row.channel, row.actor_id) == ("success", "agent", world.alice.id)
    assert row.rule_ids == ["BR-10", "BR-13"]
    assert row.ticket_id == all_tickets(session)[0].id
    assert row.details["item_code"] == "SW-FREE"


def test_the_item_asked_for_after_the_limit_window_is_allowed_again(setup, session, frozen_clock):
    world, conversation = setup
    ask(session, frozen_clock, world, conversation, "HW-HEADSET")
    request = catalog_requests_of(session)[0]
    request.status, request.updated_at = "fulfilled", frozen_clock.now()
    ticket_of(session, request).status = "resolved"
    session.flush()
    assert (
        ask(session, frozen_clock, world, conversation, "HW-HEADSET-2").decision.reason
        == "device_limit_reached"
    )

    frozen_clock.advance(timedelta(days=181))
    result = ask(session, frozen_clock, world, conversation, "HW-HEADSET-2")

    assert result.data["result"] == "queued"
