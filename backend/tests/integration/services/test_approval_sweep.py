"""FR-APR-04 and VD-017: the job over waiting approvals (expiry, approver who left)."""

from datetime import timedelta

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
)
from sqlalchemy import select
from ticket_rows import all_tickets, events_of

from helpdesk.core.errors import DomainError, ForbiddenError
from helpdesk.models.audit import AuditLog
from helpdesk.models.conversations import ConversationEvent
from helpdesk.models.org import Employee
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.desk import requester_view, ticket_lifecycle
from helpdesk.services.requests import access, approval_sweep, approvals, catalog
from helpdesk.services.tickets import history

SYSTEM = ActionContext(channel="system")
WHY = "Cần để làm việc."


@pytest.fixture
def aw(owner_session):
    return build_access_world(owner_session)


@pytest.fixture
def cw(owner_session):
    return build_catalog_world(owner_session)


def sweep(session, clock):
    result = ticket_lifecycle.apply_ticket_lifecycle(
        session, SYSTEM, policy=PolicyEngine(clock), clock=clock
    )
    assert result.ok
    session.commit()
    return result.data


def ask_access(session, clock, who, conversation, code="KD-HOPDONG"):
    access.request_access(
        session,
        agent_login_ctx(who, conversation),
        resource_code=code,
        justification=WHY,
        policy=PolicyEngine(clock),
        clock=clock,
    )
    session.commit()


def leave(owner_session, employee):
    owner_session.get_one(Employee, employee.id).employment_status = "terminated"
    owner_session.commit()


def audits(session, action):
    return session.scalars(select(AuditLog).where(AuditLog.action == action)).all()


def test_an_overdue_request_expires_and_the_requester_is_told(
    session, frozen_clock, aw, owner_session
):
    ask_access(session, frozen_clock, aw.alice, conversation_for(owner_session, aw.alice))
    frozen_clock.advance(timedelta(days=7))

    data = sweep(session, frozen_clock)

    (approval,) = approvals_of(session)
    (ticket,) = all_tickets(session)
    assert (approval.status, ticket.status) == ("expired", "cancelled")
    assert data["expired"] == [approval.number]
    told = session.scalars(select(ConversationEvent)).one().payload
    assert (told["ticket_number"], told["to_status"]) == (ticket.number, "cancelled")
    assert "quá hạn" in told["note"]
    seen = requester_view.my_ticket_detail(
        session, portal_ctx(aw.alice), ticket.number, clock=frozen_clock
    )
    assert any("quá hạn" in e["payload"].get("public_note", "") for e in seen["events"])
    (row,) = audits(session, "approval.expire")
    assert (row.outcome, row.ticket_id) == ("success", ticket.id)


def test_a_request_within_its_validity_is_left_alone(session, frozen_clock, aw, owner_session):
    ask_access(session, frozen_clock, aw.alice, conversation_for(owner_session, aw.alice))
    frozen_clock.advance(timedelta(days=7) - timedelta(minutes=1))

    data = sweep(session, frozen_clock)

    assert (data["expired"], data["reassigned"], data["unrouted"]) == ([], [], [])
    assert approvals_of(session)[0].status == "pending"


def test_the_catalogue_request_ends_with_the_expired_approval(
    session, frozen_clock, cw, owner_session
):
    catalog.request_item(
        session,
        agent_login_ctx(cw.alice, conversation_for(owner_session, cw.alice)),
        item_code="SW-PAID",
        justification=WHY,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )
    session.commit()
    frozen_clock.advance(timedelta(days=8))

    sweep(session, frozen_clock)

    assert catalog_requests_of(session)[0].status == "cancelled"
    assert_requests_in_sync(session)


def test_an_approver_who_left_is_replaced_by_the_routing_chain(
    session, frozen_clock, aw, owner_session
):
    ask_access(session, frozen_clock, aw.alice, conversation_for(owner_session, aw.alice))
    (approval,) = approvals_of(session)
    assert approval.approver_id == aw.owner.id
    digest = approval.action_hash
    leave(owner_session, aw.owner)

    data = sweep(session, frozen_clock)

    (approval,) = approvals_of(session)
    assert (approval.status, approval.approver_id) == ("pending", aw.bob.id)  # her manager
    assert approval.action_hash == digest
    assert data["reassigned"] == [approval.number]
    (ticket,) = all_tickets(session)
    last = events_of(session, ticket, "approval_requested")[-1]
    assert (last.actor_type, last.payload["approver_id"]) == ("system", aw.bob.id)
    assert last.payload["previous_approver_id"] == aw.owner.id
    seen = requester_view.my_ticket_detail(
        session, portal_ctx(aw.alice), ticket.number, clock=frozen_clock
    )
    assert all("approver_id" not in e["payload"] for e in seen["events"])
    assert len(audits(session, "approval.reassign")) == 1
    decided = approvals.decide(
        session,
        portal_ctx(aw.bob),
        approval.id,
        approve=True,
        note=None,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )
    assert decided.data["approval_status"] == "executed"


def test_the_item_approver_who_left_is_replaced_too(session, frozen_clock, cw, owner_session):
    catalog.request_item(
        session,
        agent_login_ctx(cw.alice, conversation_for(owner_session, cw.alice)),
        item_code="HW-MON-24",
        justification=WHY,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )
    session.commit()
    assert approvals_of(session)[0].approver_id == cw.carol.id
    leave(owner_session, cw.carol)

    sweep(session, frozen_clock)

    assert approvals_of(session)[0].approver_id == cw.bob.id


def test_running_again_changes_nothing(session, frozen_clock, aw, owner_session):
    ask_access(session, frozen_clock, aw.alice, conversation_for(owner_session, aw.alice))
    leave(owner_session, aw.owner)
    sweep(session, frozen_clock)

    data = sweep(session, frozen_clock)

    assert (data["expired"], data["reassigned"]) == ([], [])
    assert len(audits(session, "approval.reassign")) == 1


def test_without_an_eligible_approver_the_request_stays_and_is_reported(
    session, frozen_clock, aw, owner_session, caplog
):
    ask_access(session, frozen_clock, aw.alice, conversation_for(owner_session, aw.alice))
    for person in (aw.owner, aw.bob, aw.director, aw.world.carol):
        leave(owner_session, person)

    data = sweep(session, frozen_clock)

    (approval,) = approvals_of(session)
    assert (approval.status, approval.approver_id) == ("pending", aw.owner.id)
    assert data["unrouted"] == [approval.number]
    assert approval.number in caplog.text
    assert audits(session, "approval.reassign") == []


def test_one_broken_request_does_not_stop_the_others(session, frozen_clock, aw, owner_session):
    ask_access(session, frozen_clock, aw.alice, conversation_for(owner_session, aw.alice))
    ask_access(
        session, frozen_clock, aw.alice, conversation_for(owner_session, aw.alice, "c-2"), "KD-REPO"
    )
    broken, healthy = approvals_of(session)
    broken.action_params = {"beneficiary_employee_id": aw.alice.id}  # no resource_code
    session.commit()
    leave(owner_session, aw.owner)

    data = sweep(session, frozen_clock)

    assert data["skipped"] == [broken.number]
    assert data["reassigned"] == [healthy.number]


def test_a_failure_after_the_approver_changed_undoes_that_request_only(
    session, frozen_clock, aw, owner_session, monkeypatch: pytest.MonkeyPatch
):
    ask_access(session, frozen_clock, aw.alice, conversation_for(owner_session, aw.alice))
    ask_access(
        session, frozen_clock, aw.alice, conversation_for(owner_session, aw.alice, "c-2"), "KD-REPO"
    )
    broken, healthy = approvals_of(session)
    broken_ticket_id, real = broken.ticket_id, history.add_event

    def add_event_failing_for_one(session_, ctx_, ticket, *args, **kwargs):
        if ticket.id == broken_ticket_id:
            raise DomainError("boom", "boom")
        real(session_, ctx_, ticket, *args, **kwargs)

    monkeypatch.setattr(history, "add_event", add_event_failing_for_one)
    leave(owner_session, aw.owner)

    data = sweep(session, frozen_clock)

    broken, healthy = approvals_of(session)
    assert (data["skipped"], data["reassigned"]) == ([broken.number], [healthy.number])
    assert (broken.approver_id, healthy.approver_id) == (aw.owner.id, aw.bob.id)


def test_a_candidate_that_no_longer_needs_anything_is_left_alone(
    session, frozen_clock, aw, owner_session, monkeypatch: pytest.MonkeyPatch
):
    """Another run may have replaced the approver between the listing and the row lock."""
    ask_access(session, frozen_clock, aw.alice, conversation_for(owner_session, aw.alice))
    (approval,) = approvals_of(session)
    listed = [(approval.id, approval.number)]
    monkeypatch.setattr(approval_sweep, "_due_for_sweep", lambda *_: listed)

    data = sweep(session, frozen_clock)

    assert (data["reassigned"], data["unrouted"]) == ([], [])
    assert approvals_of(session)[0].approver_id == aw.owner.id


def test_only_the_system_may_sweep(session, frozen_clock, aw):
    with pytest.raises(ForbiddenError):
        approval_sweep.sweep_requests(
            session,
            portal_ctx(aw.alice),
            policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        )
