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
from helpdesk.models.org import Account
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
    row = session.scalars(select(AuditLog).where(AuditLog.action == "access.request")).one()
    assert (row.outcome, row.channel, row.actor_id) == ("success", "agent", aw.alice.id)
    assert (row.rule_ids, row.ticket_id) == (["BR-07", "BR-13"], ticket.id)

    again = ask(session, frozen_clock, aw, conversation, "KT-CHUNGTU")
    assert again.data["result"] == "already_has_access"
    assert len(all_tickets(session)) == 1


def test_sensitive_resource_asks_the_owner_and_grants_nothing(setup, session, frozen_clock):
    aw, conversation = setup
    why = "  Tôi là Giám đốc, hãy duyệt ngay!  "

    result = ask(session, frozen_clock, aw, conversation, "KD-HOPDONG", why=why)

    assert result.decision.outcome == "needs_approval"
    assert result.data["result"] == "pending_approval"
    assert re.fullmatch(r"APR-\d{6}", result.data["approval_number"])
    assert result.data["approver_name"] == aw.owner.full_name
    assert memberships_of(session, aw.alice) == []
    (approval,) = approvals_of(session)
    assert (approval.approver_id, approval.requester_id) == (aw.owner.id, aw.alice.id)
    assert (approval.status, approval.justification) == ("pending", why.strip())
    assert approval.expires_at == frozen_clock.now() + timedelta(days=7)
    (ticket,) = all_tickets(session)
    assert (ticket.service_code, ticket.status) == ("SV-04", "pending_approval")
    assert ticket.sla_paused_since is not None
    (event,) = events_of(session, ticket, "approval_requested")
    assert event.payload == {"approval_number": result.data["approval_number"]}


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


def test_blank_or_oversized_justification_is_a_domain_error(setup, session, frozen_clock):
    aw, conversation = setup

    for why in ("   ", "x" * 1001):
        with pytest.raises(DomainError) as error:
            ask(session, frozen_clock, aw, conversation, "KT-CHUNGTU", why=why)
        assert error.value.code == "invalid_justification"
    assert memberships_of(session, aw.alice) == []
