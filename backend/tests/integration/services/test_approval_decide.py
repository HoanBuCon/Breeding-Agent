import itertools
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
from sqlalchemy import event as sa_event
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from ticket_rows import all_tickets, events_of

from helpdesk.core.clock import local_iso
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


def test_approval_grants_the_access_and_resolves_the_ticket(setup, session, frozen_clock):
    aw, _, approval = setup

    result = decide(session, frozen_clock, approval, aw.owner, note="Đồng ý.")

    assert result.ok
    assert result.data["approval_status"] == "executed"
    assert result.data["ticket_status"] == "resolved"
    (membership,) = memberships_of(session, aw.alice)
    assert membership.granted_via == "approval"
    assert membership.source_ticket_id == approval.ticket_id
    session.refresh(approval)
    assert (approval.status, approval.decision_note) == ("executed", "Đồng ý.")
    assert approval.decided_at == approval.executed_at == frozen_clock.now()


def test_decision_and_execution_are_both_audited(setup, session, frozen_clock):
    aw, _, approval = setup

    decide(session, frozen_clock, approval, aw.owner)

    (decided,) = audit_rows(session, "approval.decide")
    (executed,) = audit_rows(session, "approval.execute")
    assert (decided.channel, decided.actor_id, decided.outcome) == (
        "portal",
        aw.owner.id,
        "success",
    )
    assert (executed.channel, executed.actor_id, executed.outcome) == ("system", None, "success")
    assert decided.rule_ids == ["BR-08"]
    assert executed.rule_ids == ["BR-08", "BR-09", "BR-13"]


def test_the_conversation_hears_about_one_decision_once(setup, session, frozen_clock):
    aw, conversation, approval = setup

    decide(session, frozen_clock, approval, aw.owner)

    undelivered = [e for e in conversation_events(session, conversation) if e.delivered_at is None]
    assert [e.kind for e in undelivered] == ["approval_decided"]
    assert undelivered[0].payload == {
        "approval_number": approval.number,
        "outcome": "executed",
        "ticket_number": all_tickets(session)[0].number,
        "resource_code": "KD-HOPDONG",
        "resource_name": "Tài nguyên KD-HOPDONG",
        "note": "Đã duyệt và quyền truy cập đã được cấp.",
    }


def test_rejection_ends_the_ticket_and_grants_nothing(setup, session, frozen_clock):
    aw, conversation, approval = setup

    result = decide(
        session, frozen_clock, approval, aw.owner, approve=False, note="Không đúng vai trò."
    )

    assert result.data["approval_status"] == "rejected"
    assert memberships_of(session, aw.alice) == []
    (ticket,) = all_tickets(session)
    assert ticket.status == "rejected"
    undelivered = [e for e in conversation_events(session, conversation) if e.delivered_at is None]
    assert [(e.kind, e.payload["outcome"]) for e in undelivered] == [
        ("approval_decided", "rejected")
    ]
    assert audit_rows(session, "approval.execute") == []


def test_ticket_history_records_both_steps(setup, session, frozen_clock):
    aw, _, approval = setup

    decide(session, frozen_clock, approval, aw.owner)

    (ticket,) = all_tickets(session)
    (decided,) = events_of(session, ticket, "approval_decided")
    assert decided.payload == {"approval_number": approval.number, "outcome": "executed"}
    assert decided.actor_type == "system"
    assert events_of(session, ticket, "sla_resumed")


def test_requester_cannot_approve_their_own_request(setup, session, frozen_clock):
    aw, _, approval = setup

    result = decide(session, frozen_clock, approval, aw.alice)

    assert (result.decision.outcome, result.decision.reason) == ("denied", "self_approval")
    session.refresh(approval)
    assert approval.status == "pending"
    assert memberships_of(session, aw.alice) == []
    (row,) = audit_rows(session, "approval.decide")
    assert row.outcome == "denied"


def test_someone_who_is_not_the_approver_is_refused(setup, session, frozen_clock):
    aw, _, approval = setup

    result = decide(session, frozen_clock, approval, aw.bob)

    assert result.decision.reason == "actor_not_approver"


def test_the_agent_channel_cannot_decide(setup, session, frozen_clock):
    aw, conversation, approval = setup

    result = approvals.decide(
        session,
        agent_login_ctx(aw.owner, conversation),
        approval.id,
        approve=True,
        note=None,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )

    assert result.decision.outcome == "denied"
    assert memberships_of(session, aw.alice) == []


def test_a_decided_request_cannot_be_decided_again(setup, session, frozen_clock):
    aw, _, approval = setup
    decide(session, frozen_clock, approval, aw.owner)

    again = decide(session, frozen_clock, approval, aw.owner)

    assert again.decision.reason == "approval_not_pending"
    assert len(memberships_of(session, aw.alice)) == 1
    assert len(audit_rows(session, "approval.execute")) == 1


def test_unknown_approval_is_denied(setup, session, frozen_clock):
    aw, _, _ = setup

    result = approvals.decide(
        session,
        portal_ctx(aw.owner),
        999_999,
        approve=True,
        note=None,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )

    assert result.decision.reason == "approval_not_found"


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


def test_note_is_limited(setup, session, frozen_clock):
    aw, _, approval = setup

    with pytest.raises(DomainError) as error:
        decide(session, frozen_clock, approval, aw.owner, note="x" * 501)

    assert error.value.code == "invalid_note"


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


def test_requester_who_left_before_the_decision_fails_the_execution(
    setup, owner_session, session, frozen_clock
):
    aw, _, approval = setup
    aw.alice.employment_status = "terminated"
    owner_session.add(aw.alice)
    owner_session.commit()

    result = decide(session, frozen_clock, approval, aw.owner)

    assert result.data["approval_status"] == "execution_failed"
    assert memberships_of(session, aw.alice) == []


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


def test_beneficiary_edited_to_someone_else_is_not_executed(setup, session, frozen_clock):
    aw, _, approval = setup
    bob_account = session.scalars(select(Account).where(Account.employee_id == aw.bob.id)).one()
    session.execute(
        text(
            "UPDATE approval_requests SET action_params = "
            "jsonb_set(action_params, '{beneficiary_account_id}', to_jsonb(CAST(:id AS bigint))) "
            "WHERE id = :approval"
        ),
        {"id": bob_account.id, "approval": approval.id},
    )
    session.refresh(approval)

    decide(session, frozen_clock, approval, aw.owner)

    assert memberships_of(session, aw.bob) == []
    assert memberships_of(session, aw.alice) == []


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


def test_execution_from_a_non_system_channel_is_refused_and_changes_nothing(
    setup, session, frozen_clock
):
    aw, _, approval = setup
    decide(session, frozen_clock, approval, aw.owner, approve=False)
    session.refresh(approval)

    result = approvals.execute(
        session,
        portal_ctx(aw.owner),
        approval.id,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )

    assert result.decision.outcome == "denied"
    session.refresh(approval)
    assert approval.status == "rejected"


def test_execution_attempt_by_the_portal_does_not_fail_an_approved_request(
    setup, session, frozen_clock
):
    aw, _, approval = setup
    approval.status = "approved"
    session.flush()

    approvals.execute(
        session,
        portal_ctx(aw.owner),
        approval.id,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )

    session.refresh(approval)
    assert approval.status == "approved"


def test_system_execution_of_a_pending_request_is_refused(setup, session, frozen_clock):
    _, _, approval = setup
    system = ActionContext(channel="system")

    result = approvals.execute(
        session, system, approval.id, policy=PolicyEngine(frozen_clock), clock=frozen_clock
    )

    assert result.decision.reason == "approval_not_approved"
    session.refresh(approval)
    assert approval.status == "pending"


_COPIES = itertools.count()


def _more_pending(session, approval, count, *, action_type="grant_access", params=None):
    """``count`` pending copies of ``approval`` that differ only in number and hash."""
    for _ in range(count):
        index = next(_COPIES)
        session.add(
            ApprovalRequest(
                number=f"{approval.number}-{action_type}-{index}",
                ticket_id=approval.ticket_id,
                requester_id=approval.requester_id,
                approver_id=approval.approver_id,
                action_type=action_type,
                action_params=params or approval.action_params,
                action_hash=f"{action_type}-{index}",
                justification=approval.justification,
                status="pending",
                expires_at=approval.expires_at,
                created_at=approval.created_at,
            )
        )
    session.flush()


def _statements(session, run):
    seen: list[str] = []

    def record(conn, cursor, statement, parameters, context, executemany):
        seen.append(statement)

    bind = session.get_bind()
    sa_event.listen(bind, "before_cursor_execute", record)
    try:
        run()
    finally:
        sa_event.remove(bind, "before_cursor_execute", record)
    return len(seen)


def test_the_pending_list_costs_the_same_for_two_rows_or_many_of_both_types(
    setup, session, frozen_clock
):
    aw, _, approval = setup
    ctx = portal_ctx(aw.owner)
    item = {"item_code": "SW-PAID", "beneficiary_employee_id": aw.alice.id}
    _more_pending(session, approval, 1)
    _more_pending(session, approval, 1, action_type="fulfil_catalog_item", params=item)
    few = _statements(session, lambda: approval_views.list_pending_for(session, ctx))

    _more_pending(session, approval, 9)
    _more_pending(session, approval, 9, action_type="fulfil_catalog_item", params=item)
    many = _statements(session, lambda: approval_views.list_pending_for(session, ctx))

    rows, total = approval_views.list_pending_for(session, ctx)
    assert (len(rows), total) == (21, 21)
    assert many == few


def test_each_row_of_a_mixed_list_is_described_by_its_own_type(setup, session):
    aw, _, approval = setup
    unknown = {"item_code": "NOPE", "beneficiary_employee_id": aw.alice.id}
    _more_pending(session, approval, 1, action_type="fulfil_catalog_item", params=unknown)

    rows, _ = approval_views.list_pending_for(session, portal_ctx(aw.owner))

    by_type = {row["action_type"]: row for row in rows}
    assert by_type["grant_access"]["resource_code"] == "KD-HOPDONG"
    assert by_type["grant_access"]["resource_name"]
    assert "item_code" not in by_type["grant_access"]
    assert (
        by_type["fulfil_catalog_item"]["item_code"],
        by_type["fulfil_catalog_item"]["item_name"],
    ) == (None, None)
    assert "resource_code" not in by_type["fulfil_catalog_item"]


def test_pending_list_shows_what_the_approver_needs(setup, session, frozen_clock):
    aw, _, approval = setup

    rows, _ = approval_views.list_pending_for(session, portal_ctx(aw.owner))

    assert rows == [
        {
            "approval_number": approval.number,
            "ticket_number": all_tickets(session)[0].number,
            "requester_code": aw.alice.code,
            "requester_name": aw.alice.full_name,
            "requester_verification": "session",
            "action_type": "grant_access",
            "status": "pending",
            "ticket_subject": all_tickets(session)[0].subject,
            "resource_code": "KD-HOPDONG",
            "resource_name": "Tài nguyên KD-HOPDONG",
            "justification": WHY,
            "created_at": local_iso(approval.created_at),
            "expires_at": local_iso(approval.expires_at),
        }
    ]


def test_pending_list_is_empty_for_everyone_else(setup, session, frozen_clock):
    aw, conversation, _ = setup

    assert approval_views.list_pending_for(session, portal_ctx(aw.alice)) == ([], 0)
    assert approval_views.list_pending_for(session, agent_login_ctx(aw.owner, conversation)) == (
        [],
        0,
    )


def test_pending_list_drops_a_request_once_decided(setup, session, frozen_clock):
    aw, _, approval = setup
    decide(session, frozen_clock, approval, aw.owner, approve=False)

    assert approval_views.list_pending_for(session, portal_ctx(aw.owner)) == ([], 0)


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


@pytest.mark.parametrize("note", ["", "  \n "])
def test_a_rejection_needs_a_written_reason_and_changes_nothing_without_one(
    setup, session, frozen_clock, note
):
    aw, _, approval = setup

    with pytest.raises(DomainError) as error:
        decide(session, frozen_clock, approval, aw.owner, approve=False, note=note)

    assert error.value.code == "invalid_rejection_reason"
    session.refresh(approval)
    assert approval.status == "pending"
    assert audit_rows(session, "approval.decide") == []


def test_a_rejection_with_no_note_at_all_is_refused_too(setup, session, frozen_clock):
    aw, _, approval = setup

    with pytest.raises(DomainError) as error:
        approvals.decide(
            session,
            portal_ctx(aw.owner),
            approval.id,
            approve=False,
            note=None,
            policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        )

    assert error.value.code == "invalid_rejection_reason"


def test_an_approval_needs_no_reason(setup, session, frozen_clock):
    aw, _, approval = setup

    result = decide(session, frozen_clock, approval, aw.owner, approve=True, note=None)

    assert result.data["approval_status"] == "executed"


def test_a_stranger_is_denied_before_the_reason_is_looked_at(setup, session, frozen_clock):
    aw, _, approval = setup

    result = decide(session, frozen_clock, approval, aw.alice, approve=False, note="")

    assert result.decision.outcome == "denied"
    session.refresh(approval)
    assert approval.status == "pending"


def test_a_rejection_puts_its_reason_in_the_history_and_the_conversation_event(
    setup, session, frozen_clock
):
    aw, conversation, approval = setup

    decide(session, frozen_clock, approval, aw.owner, approve=False, note="  Thiếu phê duyệt.  ")

    (ticket,) = all_tickets(session)
    (decided,) = events_of(session, ticket, "approval_decided")
    assert decided.payload == {
        "approval_number": approval.number,
        "outcome": "rejected",
        "rejection_reason": "Thiếu phê duyệt.",
    }
    (announced,) = [e for e in conversation_events(session, conversation) if e.delivered_at is None]
    assert announced.payload["rejection_reason"] == "Thiếu phê duyệt."
    assert "reason" not in announced.payload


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
