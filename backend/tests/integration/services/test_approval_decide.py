from datetime import timedelta

import pytest
from access_rows import (
    agent_login_ctx,
    approvals_of,
    build_access_world,
    conversation_for,
    memberships_of,
    portal_ctx,
)
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from ticket_rows import all_tickets, events_of

from helpdesk.core.errors import DomainError
from helpdesk.models.audit import AuditLog
from helpdesk.models.conversations import ConversationEvent
from helpdesk.models.itsm import ApprovalRequest, Ticket
from helpdesk.models.org import Account
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.requests import access, approval_views, approvals

WHY = "Cần xem hợp đồng để chuẩn bị báo giá cho khách."


@pytest.fixture
def setup(owner_session, session, frozen_clock):
    """Alice has asked for KD-HOPDONG; the owner is the approver."""
    aw = build_access_world(owner_session)
    conversation = conversation_for(owner_session, aw.alice)
    access.request_access(
        session,
        agent_login_ctx(aw.alice, conversation),
        resource_code="KD-HOPDONG",
        justification=WHY,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )
    (approval,) = approvals_of(session)
    return aw, conversation, approval


REJECTION_REASON = "Không phù hợp với vai trò."


def decide(session, clock, approval, who, *, approve=True, note=None):
    """A rejection gets a reason unless ``note`` says otherwise (pass "" to leave it blank)."""
    return approvals.decide(
        session,
        portal_ctx(who),
        approval.id,
        approve=approve,
        note=REJECTION_REASON if note is None and not approve else note,
        policy=PolicyEngine(clock),
        clock=clock,
    )


def audit_rows(session, action):
    return list(
        session.scalars(select(AuditLog).where(AuditLog.action == action).order_by(AuditLog.id))
    )


def conversation_events(session, conversation):
    session.expire_all()
    return list(
        session.scalars(
            select(ConversationEvent)
            .where(ConversationEvent.conversation_id == conversation.id)
            .order_by(ConversationEvent.id)
        )
    )


def test_approval_grants_the_access_resolves_the_ticket_and_records_both_steps(
    setup, session, frozen_clock
):
    aw, conversation, approval = setup

    result = decide(session, frozen_clock, approval, aw.owner, note="Đồng ý.")

    assert result.ok
    assert (result.data["approval_status"], result.data["ticket_status"]) == (
        "executed",
        "resolved",
    )
    (membership,) = memberships_of(session, aw.alice)
    assert (membership.granted_via, membership.source_ticket_id) == (
        "approval",
        approval.ticket_id,
    )
    session.refresh(approval)
    assert (approval.status, approval.decision_note) == ("executed", "Đồng ý.")
    assert approval.decided_at == approval.executed_at == frozen_clock.now()
    (decided,) = audit_rows(session, "approval.decide")
    (executed,) = audit_rows(session, "approval.execute")
    assert (decided.channel, decided.actor_id, decided.rule_ids) == (
        "portal",
        aw.owner.id,
        ["BR-08"],
    )
    assert (executed.channel, executed.actor_id, executed.rule_ids) == (
        "system",
        None,
        ["BR-08", "BR-09", "BR-13"],
    )
    (ticket,) = all_tickets(session)
    assert events_of(session, ticket, "sla_resumed")
    (told,) = [e for e in conversation_events(session, conversation) if e.delivered_at is None]
    assert (told.kind, told.payload["outcome"]) == ("approval_decided", "executed")
    assert told.payload["resource_code"] == "KD-HOPDONG"

    again = decide(session, frozen_clock, approval, aw.owner)
    assert again.decision.reason == "approval_not_pending"
    assert len(audit_rows(session, "approval.execute")) == 1


def test_rejection_ends_the_ticket_grants_nothing_and_passes_on_the_reason(
    setup, session, frozen_clock
):
    aw, conversation, approval = setup

    result = decide(
        session, frozen_clock, approval, aw.owner, approve=False, note="  Thiếu phê duyệt.  "
    )

    assert result.data["approval_status"] == "rejected"
    assert memberships_of(session, aw.alice) == []
    (ticket,) = all_tickets(session)
    assert ticket.status == "rejected"
    (decided,) = events_of(session, ticket, "approval_decided")
    assert decided.payload == {
        "approval_number": approval.number,
        "outcome": "rejected",
        "rejection_reason": "Thiếu phê duyệt.",
    }
    (told,) = [e for e in conversation_events(session, conversation) if e.delivered_at is None]
    assert told.payload["rejection_reason"] == "Thiếu phê duyệt."
    assert audit_rows(session, "approval.execute") == []


def test_only_the_approver_on_the_portal_may_decide(setup, session, frozen_clock):
    aw, conversation, approval = setup

    own = decide(session, frozen_clock, approval, aw.alice, approve=False, note="")
    other = decide(session, frozen_clock, approval, aw.bob)
    by_agent = approvals.decide(
        session,
        agent_login_ctx(aw.owner, conversation),
        approval.id,
        approve=True,
        note=None,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )

    assert (own.decision.outcome, own.decision.reason) == ("denied", "self_approval")
    assert other.decision.reason == "actor_not_approver"
    assert by_agent.decision.outcome == "denied"
    session.refresh(approval)
    assert approval.status == "pending"
    assert memberships_of(session, aw.alice) == []
    assert {row.outcome for row in audit_rows(session, "approval.decide")} == {"denied"}


def test_expired_request_cannot_be_decided(setup, session, frozen_clock):
    aw, _, approval = setup
    frozen_clock.advance(timedelta(days=7))

    with pytest.raises(DomainError) as error:
        decide(session, frozen_clock, approval, aw.owner)

    assert error.value.code == "approval_expired"


def test_asking_again_after_expiry_closes_the_old_request_and_opens_a_new_one(
    setup, session, frozen_clock
):
    aw, conversation, old = setup
    frozen_clock.advance(timedelta(days=7))

    result = access.request_access(
        session,
        agent_login_ctx(aw.alice, conversation),
        resource_code="KD-HOPDONG",
        justification=WHY,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )

    assert result.data["result"] == "pending_approval"
    session.refresh(old)
    assert old.status == "expired"
    assert sorted(a.status for a in approvals_of(session)) == ["expired", "pending"]
    assert sorted(t.status for t in all_tickets(session)) == ["cancelled", "pending_approval"]


def test_requester_disabled_before_the_decision_fails_the_execution(
    setup, owner_session, session, frozen_clock
):
    aw, conversation, approval = setup
    account = owner_session.scalars(select(Account).where(Account.employee_id == aw.alice.id)).one()
    account.status = "disabled"
    owner_session.commit()

    result = decide(session, frozen_clock, approval, aw.owner)

    assert result.ok
    assert result.data["approval_status"] == "execution_failed"
    assert result.data["ticket_status"] == "triaged"
    assert memberships_of(session, aw.alice) == []
    (refusal,) = audit_rows(session, "approval.execute")
    assert (refusal.outcome, refusal.details["reason"]) == ("denied", "account_disabled")
    undelivered = [e for e in conversation_events(session, conversation) if e.delivered_at is None]
    assert [(e.kind, e.payload["outcome"]) for e in undelivered] == [
        ("approval_decided", "execution_failed")
    ]


def test_parameters_edited_after_creation_are_not_executed(setup, session, frozen_clock):
    aw, _, approval = setup
    session.execute(
        text(
            "UPDATE approval_requests SET action_params = "
            "jsonb_set(action_params, '{resource_code}', '\"KT-CHUNGTU\"') WHERE id = :id"
        ),
        {"id": approval.id},
    )
    session.refresh(approval)

    result = decide(session, frozen_clock, approval, aw.owner)

    assert result.data["approval_status"] == "execution_failed"
    assert memberships_of(session, aw.alice) == []
    (refusal,) = audit_rows(session, "approval.execute")
    assert refusal.details["reason"] == "approval_params_changed"
    assert "BR-09" in refusal.rule_ids


def test_approver_who_left_cannot_decide(setup, owner_session, session, frozen_clock):
    aw, _, approval = setup
    aw.owner.employment_status = "terminated"
    owner_session.add(aw.owner)
    owner_session.commit()

    result = decide(session, frozen_clock, approval, aw.owner)

    assert result.decision.reason == "approver_inactive"


def test_ticket_cancelled_meanwhile_stops_the_decision(setup, owner_session, session, frozen_clock):
    aw, _, approval = setup
    ticket = session.get_one(Ticket, approval.ticket_id)
    ticket.status = "cancelled"
    ticket.sla_paused_since = None
    session.flush()

    with pytest.raises(DomainError) as error:
        decide(session, frozen_clock, approval, aw.owner)

    assert error.value.code == "ticket_not_waiting"


def test_only_the_system_executes_and_only_an_approved_request(setup, session, frozen_clock):
    aw, _, approval = setup
    policy = PolicyEngine(frozen_clock)

    early = approvals.execute(
        session,
        ActionContext(channel="system"),
        approval.id,
        policy=policy,
        clock=frozen_clock,
    )
    approval.status = "approved"
    session.flush()
    by_portal = approvals.execute(
        session, portal_ctx(aw.owner), approval.id, policy=policy, clock=frozen_clock
    )

    assert early.decision.reason == "approval_not_approved"
    assert by_portal.decision.outcome == "denied"
    session.refresh(approval)
    assert approval.status == "approved"


def test_each_row_of_a_mixed_list_is_described_by_its_own_type(setup, session):
    aw, _, approval = setup
    session.add(
        ApprovalRequest(
            number="APR-ITEM",
            ticket_id=approval.ticket_id,
            requester_id=approval.requester_id,
            approver_id=approval.approver_id,
            action_type="fulfil_catalog_item",
            action_params={"item_code": "NOPE", "beneficiary_employee_id": aw.alice.id},
            action_hash="item",
            justification=WHY,
            status="pending",
            expires_at=approval.expires_at,
            created_at=approval.created_at,
        )
    )
    session.flush()

    rows, total = approval_views.list_pending_for(session, portal_ctx(aw.owner))

    assert total == 2
    by_type = {row["action_type"]: row for row in rows}
    assert by_type["grant_access"]["resource_code"] == "KD-HOPDONG"
    assert "item_code" not in by_type["grant_access"]
    assert by_type["fulfil_catalog_item"]["item_name"] is None
    assert "resource_code" not in by_type["fulfil_catalog_item"]


def test_pending_list_is_empty_for_everyone_else(setup, session, frozen_clock):
    aw, conversation, _ = setup

    assert approval_views.list_pending_for(session, portal_ctx(aw.alice)) == ([], 0)
    assert approval_views.list_pending_for(session, agent_login_ctx(aw.owner, conversation)) == (
        [],
        0,
    )


def test_rolling_back_the_transaction_leaves_no_event_and_no_grant(
    owner_session, app_engine, frozen_clock
):
    aw = build_access_world(owner_session)
    conversation = conversation_for(owner_session, aw.alice)
    with Session(app_engine) as db:
        access.request_access(
            db,
            agent_login_ctx(aw.alice, conversation),
            resource_code="KD-HOPDONG",
            justification=WHY,
            policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        )
        db.commit()
    (approval,) = approvals_of(owner_session)

    with Session(app_engine) as db:
        decide(db, frozen_clock, approval, aw.owner)
        db.rollback()

    assert approvals_of(owner_session)[0].status == "pending"
    assert [e.kind for e in conversation_events(owner_session, conversation)] == []
    assert memberships_of(owner_session, aw.alice) == []
    with Session(app_engine) as db:
        decide(db, frozen_clock, approval, aw.owner)
        db.commit()
    assert approvals_of(owner_session)[0].status == "executed"
    assert [e.kind for e in conversation_events(owner_session, conversation)].count(
        "approval_decided"
    ) == 1


def test_a_rejection_needs_a_written_reason_and_changes_nothing_without_one(
    setup, session, frozen_clock
):
    aw, _, approval = setup

    for note in (None, "  \n "):
        with pytest.raises(DomainError) as error:
            approvals.decide(
                session,
                portal_ctx(aw.owner),
                approval.id,
                approve=False,
                note=note,
                policy=PolicyEngine(frozen_clock),
                clock=frozen_clock,
            )
        assert error.value.code == "invalid_rejection_reason"

    session.refresh(approval)
    assert approval.status == "pending"
    assert audit_rows(session, "approval.decide") == []


def test_the_note_of_an_approval_reaches_the_requester_nowhere(setup, session, frozen_clock):
    aw, conversation, approval = setup
    secret_note = "Ghi chú riêng của người duyệt"

    decide(session, frozen_clock, approval, aw.owner, approve=True, note=secret_note)

    (ticket,) = all_tickets(session)
    (decided,) = events_of(session, ticket, "approval_decided")
    assert secret_note not in str(decided.payload)
    assert "rejection_reason" not in decided.payload
    for event in conversation_events(session, conversation):
        assert secret_note not in str(event.payload)
        assert "rejection_reason" not in event.payload
