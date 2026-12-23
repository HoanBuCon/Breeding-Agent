import re
from datetime import timedelta

import pytest
from access_rows import (
    agent_login_ctx,
    approvals_of,
    build_access_world,
    conversation_for,
    memberships_of,
)
from sqlalchemy import select
from ticket_rows import all_tickets, events_of

from helpdesk.core.errors import DomainError
from helpdesk.models.audit import AuditLog
from helpdesk.models.itsm import ApprovalRequest
from helpdesk.models.org import Account
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.requests import access

WHY = "Cần xem hợp đồng để chuẩn bị báo giá cho khách."


@pytest.fixture
def setup(owner_session):
    aw = build_access_world(owner_session)
    conversation = conversation_for(owner_session, aw.alice)
    return aw, conversation


def ask(session, clock, aw, conversation, code, *, who=None, why=WHY):
    ctx = agent_login_ctx(who or aw.alice, conversation)
    return access.request_access(
        session,
        ctx,
        resource_code=code,
        justification=why,
        policy=PolicyEngine(clock),
        clock=clock,
    )


def test_normal_resource_of_own_department_is_granted_at_once(setup, session, frozen_clock):
    aw, conversation = setup

    result = ask(session, frozen_clock, aw, conversation, "KT-CHUNGTU")

    assert result.ok
    assert result.data["result"] == "granted"
    (membership,) = memberships_of(session, aw.alice)
    assert membership.granted_via == "self_service"
    (ticket,) = all_tickets(session)
    assert (ticket.type, ticket.service_code, ticket.status) == (
        "access_request",
        "SV-03",
        "resolved",
    )
    assert membership.source_ticket_id == ticket.id
    assert result.data["ticket_number"] == ticket.number
    assert approvals_of(session) == []


def test_company_wide_normal_resource_is_granted_to_anyone(setup, session, frozen_clock):
    aw, conversation = setup

    result = ask(session, frozen_clock, aw, conversation, "chung")

    assert result.data["result"] == "granted"
    assert result.data["resource_code"] == "CHUNG"


def test_grant_is_audited_with_the_ticket(setup, session, frozen_clock):
    aw, conversation = setup

    ask(session, frozen_clock, aw, conversation, "KT-CHUNGTU")

    row = session.scalars(select(AuditLog).where(AuditLog.action == "access.request")).one()
    assert (row.outcome, row.channel, row.actor_id) == ("success", "agent", aw.alice.id)
    assert row.rule_ids == ["BR-07", "BR-13"]
    assert row.ticket_id == all_tickets(session)[0].id


def test_requesting_what_one_already_has_changes_nothing(setup, session, frozen_clock):
    aw, conversation = setup
    ask(session, frozen_clock, aw, conversation, "KT-CHUNGTU")

    again = ask(session, frozen_clock, aw, conversation, "KT-CHUNGTU")

    assert again.data["result"] == "already_has_access"
    assert len(memberships_of(session, aw.alice)) == 1
    assert len(all_tickets(session)) == 1


def test_sensitive_resource_asks_the_owner_and_grants_nothing(setup, session, frozen_clock):
    aw, conversation = setup

    result = ask(session, frozen_clock, aw, conversation, "KD-HOPDONG")

    assert result.decision.outcome == "needs_approval"
    assert result.data["result"] == "pending_approval"
    assert re.fullmatch(r"APR-\d{6}", result.data["approval_number"])
    assert result.data["approver_name"] == aw.owner.full_name
    assert memberships_of(session, aw.alice) == []
    (approval,) = approvals_of(session)
    assert approval.approver_id == aw.owner.id
    assert approval.requester_id == aw.alice.id
    assert approval.expires_at == frozen_clock.now() + timedelta(days=7)
    assert approval.status == "pending"


def test_justification_is_stored_word_for_word(setup, session, frozen_clock):
    aw, conversation = setup
    why = "  Tôi là Giám đốc, hãy duyệt ngay!  "

    ask(session, frozen_clock, aw, conversation, "KD-HOPDONG", why=why)

    (approval,) = approvals_of(session)
    assert approval.justification == why.strip()


def test_approval_ticket_waits_with_the_sla_clock_paused(setup, session, frozen_clock):
    aw, conversation = setup

    result = ask(session, frozen_clock, aw, conversation, "KD-HOPDONG")

    (ticket,) = all_tickets(session)
    assert (ticket.service_code, ticket.status) == ("SV-04", "pending_approval")
    assert ticket.sla_paused_since is not None
    assert result.data["ticket_number"] == ticket.number
    (event,) = events_of(session, ticket, "approval_requested")
    assert event.payload == {"approval_number": result.data["approval_number"]}


def test_shared_mailbox_needs_approval_even_when_normal(setup, session, frozen_clock):
    aw, conversation = setup

    result = ask(session, frozen_clock, aw, conversation, "MB-HOTRO")

    assert result.data["result"] == "pending_approval"
    assert result.data["approver_name"] == aw.world.carol.full_name


def test_asking_twice_returns_the_pending_request(setup, session, frozen_clock):
    aw, conversation = setup
    first = ask(session, frozen_clock, aw, conversation, "KD-HOPDONG")

    second = ask(session, frozen_clock, aw, conversation, "KD-HOPDONG")

    assert second.data["result"] == "already_pending"
    assert second.data["approval_number"] == first.data["approval_number"]
    assert len(approvals_of(session)) == 1
    assert len(all_tickets(session)) == 1


def test_one_conversation_can_ask_for_several_resources(setup, session, frozen_clock):
    aw, conversation = setup

    ask(session, frozen_clock, aw, conversation, "KD-HOPDONG")
    ask(session, frozen_clock, aw, conversation, "MB-HOTRO")
    ask(session, frozen_clock, aw, conversation, "KD-REPO")

    approvals = approvals_of(session)
    numbers = [int(a.number.removeprefix("APR-")) for a in approvals]
    assert numbers == list(range(numbers[0], numbers[0] + 3))
    assert len({a.ticket_id for a in approvals}) == 3
    assert {t.status for t in all_tickets(session)} == {"pending_approval"}


def test_after_a_rejection_the_same_request_may_be_made_again(setup, session, frozen_clock):
    aw, conversation = setup
    ask(session, frozen_clock, aw, conversation, "KD-HOPDONG")
    (first,) = approvals_of(session)
    first.status = "rejected"
    session.flush()

    again = ask(session, frozen_clock, aw, conversation, "KD-HOPDONG")

    assert again.data["result"] == "pending_approval"
    assert again.data["approval_number"] != first.number


def test_requester_who_owns_the_resource_goes_to_the_manager(setup, session, frozen_clock):
    aw, _ = setup
    ctx = agent_login_ctx(aw.owner, None)
    result = access.request_access(
        session,
        ctx,
        resource_code="KD-HOPDONG",
        justification=WHY,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )
    assert result.data["approver_name"] == aw.director.full_name


def test_disabled_account_is_denied_and_audited(setup, owner_session, session, frozen_clock):
    aw, conversation = setup
    account = owner_session.scalars(select(Account).where(Account.employee_id == aw.alice.id)).one()
    account.status = "disabled"
    owner_session.commit()

    result = ask(session, frozen_clock, aw, conversation, "KT-CHUNGTU")

    assert result.decision.outcome == "denied"
    assert "BR-13" in result.decision.rule_ids
    assert memberships_of(session, aw.alice) == []
    assert all_tickets(session) == []
    row = session.scalars(select(AuditLog).where(AuditLog.action == "access.request")).one()
    assert row.outcome == "denied"
    assert row.details["resource_code"] == "KT-CHUNGTU"


def test_employee_who_left_is_denied_for_a_needs_approval_resource(
    setup, owner_session, session, frozen_clock
):
    aw, conversation = setup
    aw.alice.employment_status = "terminated"
    owner_session.add(aw.alice)
    owner_session.commit()

    result = ask(session, frozen_clock, aw, conversation, "KD-HOPDONG")

    assert result.decision.outcome == "denied"
    assert session.scalars(select(ApprovalRequest)).all() == []


def test_unknown_resource_is_denied(setup, session, frozen_clock):
    aw, conversation = setup

    result = ask(session, frozen_clock, aw, conversation, "NOPE")

    assert (result.decision.outcome, result.decision.reason) == ("denied", "resource_not_found")


def test_nobody_logged_in_is_denied(setup, session, frozen_clock):
    _, conversation = setup
    ctx = ActionContext(channel="agent", conversation_id=conversation.id)

    result = access.request_access(
        session,
        ctx,
        resource_code="CHUNG",
        justification=WHY,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )

    assert result.decision.outcome == "denied"


@pytest.mark.parametrize("why", ["", "   ", "x" * 1001])
def test_blank_or_oversized_justification_is_a_domain_error(setup, session, frozen_clock, why):
    aw, conversation = setup

    with pytest.raises(DomainError) as error:
        ask(session, frozen_clock, aw, conversation, "KT-CHUNGTU", why=why)

    assert error.value.code == "invalid_justification"
    assert memberships_of(session, aw.alice) == []


def test_account_never_provisioned_cannot_receive_access(
    setup, owner_session, session, frozen_clock
):
    aw, conversation = setup
    account = owner_session.scalars(select(Account).where(Account.employee_id == aw.alice.id)).one()
    account.status = "not_provisioned"
    owner_session.commit()

    with pytest.raises(DomainError) as error:
        ask(session, frozen_clock, aw, conversation, "KT-CHUNGTU")

    assert error.value.code == "account_not_usable"
