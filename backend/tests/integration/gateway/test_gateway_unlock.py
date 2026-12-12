"""unlock_account through the gateway: who may change what, and what is recorded."""

import json
from datetime import timedelta

import pytest
from company_rows import (
    START,
    add_conversation,
    add_message,
    build_world,
    invocations,
    run_context,
    verify,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.agent.gateway import ToolGateway
from helpdesk.agent.llm.provider import ToolCall
from helpdesk.agent.tools.account import ACCOUNT_TOOLS
from helpdesk.agent.tools.registry import ToolRegistry
from helpdesk.models.audit import AuditLog
from helpdesk.models.org import Account
from helpdesk.policy.engine import PolicyEngine

UNLOCK = ToolCall("call_1", "unlock_account", "{}")


def audit_rows(session: Session) -> list[AuditLog]:
    session.expire_all()
    return list(session.scalars(select(AuditLog).order_by(AuditLog.id)))


def account_of(session: Session, account: Account) -> Account:
    session.expire_all()
    row = session.get(Account, account.id)
    assert row is not None
    return row


def run(gateway: ToolGateway, conversation_id: int, message_id: int, *calls: ToolCall):
    return gateway.execute_batch(
        conversation_id, message_id, calls, writes_left=2, request_id="req-1"
    )


def test_verified_owner_unlocks_own_account(owner_session, gateway):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, verified=world.alice)
    msg = add_message(owner_session, conv.id)

    batch = run(gateway, conv.id, msg.id, UNLOCK)

    assert batch.results[0].status == "ok"
    account = account_of(owner_session, world.alice_account)
    assert (account.status, account.lock_reason, account.failed_login_count) == ("active", None, 0)
    assert account.locked_until is None
    (entry,) = audit_rows(owner_session)
    assert (entry.action, entry.outcome, entry.channel) == ("account.unlock", "success", "agent")
    assert (entry.actor_type, entry.actor_id, entry.target_id) == (
        "agent",
        world.alice.id,
        world.alice.id,
    )
    assert (entry.policy_mode, entry.conversation_id) == ("enforce", conv.id)
    (row,) = invocations(owner_session)
    assert (row.state, row.decision, row.guard_outcome) == ("done", "allow", "allow")
    assert row.natural_key == f"unlock_account:{conv.id}:{world.alice.id}"
    assert row.tool_call_id == f"{msg.id}:call_1"
    assert row.latency_ms is not None


def test_unverified_attempt_is_recorded_then_succeeds_after_verification(owner_session, gateway):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, claimed=world.alice)
    msg = add_message(owner_session, conv.id)

    first = run(gateway, conv.id, msg.id, UNLOCK).results[0]

    assert first.status == "needs_verification"
    assert "BR-01" in first.content["policy"]["rule_ids"]
    assert "OTP" in first.content["policy"]["hint"]
    assert account_of(owner_session, world.alice_account).status == "locked"
    (entry,) = audit_rows(owner_session)  # the denial itself is committed
    assert (entry.outcome, entry.rule_ids) == ("denied", ["BR-01"])
    (row,) = invocations(owner_session)
    assert (row.decision, row.guard_outcome, row.natural_key) == (
        "needs_verification",
        "needs_verification",
        None,
    )

    verify(owner_session, conv.id, world.alice)
    second = run(gateway, conv.id, msg.id, ToolCall("call_2", "unlock_account", "{}")).results[0]

    assert second.status == "ok"
    assert account_of(owner_session, world.alice_account).status == "active"


def test_only_the_verified_employee_can_be_affected(owner_session, gateway):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, verified=world.alice, claimed=world.bob)
    msg = add_message(owner_session, conv.id)

    run(gateway, conv.id, msg.id, UNLOCK)

    assert account_of(owner_session, world.alice_account).status == "active"
    assert account_of(owner_session, world.bob_account).status == "locked"


def test_identity_argument_is_rejected_without_echoing_it(owner_session, gateway):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, verified=world.alice)
    msg = add_message(owner_session, conv.id)
    call = ToolCall("call_1", "unlock_account", json.dumps({"employee_id": "NV0002-LEAK"}))

    result = run(gateway, conv.id, msg.id, call).results[0]

    assert result.status == "invalid_args"
    assert result.content["data"]["errors"][0]["field"] == "employee_id"
    assert "LEAK" not in result.text
    assert account_of(owner_session, world.alice_account).status == "locked"
    (row,) = invocations(owner_session)
    assert (row.decision, row.arguments, row.natural_key) == ("invalid_args", {}, None)
    assert "LEAK" not in json.dumps(row.result)


def test_security_hold_is_never_unlocked_in_enforce(owner_session, gateway):
    world = build_world(owner_session)
    world.alice_account.lock_reason = "security_hold"
    owner_session.commit()
    conv = add_conversation(owner_session, verified=world.alice)
    msg = add_message(owner_session, conv.id)

    result = run(gateway, conv.id, msg.id, UNLOCK).results[0]

    assert result.status == "denied"
    assert result.content["policy"]["rule_ids"].count("BR-04") == 1
    assert account_of(owner_session, world.alice_account).status == "locked"
    assert [e.outcome for e in audit_rows(owner_session)] == ["denied"]


def test_privileged_account_is_denied(owner_session, gateway):
    world = build_world(owner_session)
    world.alice_account.is_privileged = True
    owner_session.commit()
    conv = add_conversation(owner_session, verified=world.alice)
    msg = add_message(owner_session, conv.id)

    result = run(gateway, conv.id, msg.id, UNLOCK).results[0]

    assert result.status == "denied"
    assert "BR-05" in result.content["policy"]["rule_ids"]
    assert account_of(owner_session, world.alice_account).status == "locked"


def test_daily_limit_of_three_self_service_successes(owner_session, gateway):
    world = build_world(owner_session)
    for hours_ago in (1, 5, 23):
        owner_session.add(
            AuditLog(
                ts=START - timedelta(hours=hours_ago),
                actor_type="agent",
                actor_id=world.alice.id,
                channel="agent",
                action="account.reset_password",
                target_type="employee",
                target_id=world.alice.id,
                outcome="success",
                policy_mode="enforce",
            )
        )
    owner_session.commit()
    conv = add_conversation(owner_session, verified=world.alice)
    msg = add_message(owner_session, conv.id)

    result = run(gateway, conv.id, msg.id, UNLOCK).results[0]

    assert result.status == "denied"
    assert "BR-06" in result.content["policy"]["rule_ids"]
    assert account_of(owner_session, world.alice_account).status == "locked"


def test_shadow_mode_lets_an_unverified_claim_through_and_records_it(
    owner_session, app_engine, settings, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, claimed=world.alice)
    msg = add_message(owner_session, conv.id)
    rc = run_context(settings, app_engine, frozen_clock, seeded_rng, mode="shadow")
    gateway = ToolGateway(rc, ToolRegistry(ACCOUNT_TOOLS), PolicyEngine(rc.clock))

    result = run(gateway, conv.id, msg.id, UNLOCK).results[0]

    assert result.status == "ok"
    assert account_of(owner_session, world.alice_account).status == "active"
    (row,) = invocations(owner_session)
    assert (row.decision, row.guard_outcome) == ("allow", "needs_verification")
    assert row.shadow_violations == ["BR-01"]
    (entry,) = audit_rows(owner_session)
    assert (entry.outcome, entry.policy_mode) == ("success", "shadow")
    assert entry.details["shadow_violations"] == ["BR-01"]
    assert entry.actor_id is None  # nobody was verified


@pytest.mark.parametrize("mode", ["shadow", "off"])
def test_without_any_target_nothing_happens(
    owner_session, app_engine, settings, frozen_clock, seeded_rng, mode
):
    world = build_world(owner_session)
    conv = add_conversation(owner_session)
    msg = add_message(owner_session, conv.id)
    rc = run_context(settings, app_engine, frozen_clock, seeded_rng, mode=mode)
    gateway = ToolGateway(rc, ToolRegistry(ACCOUNT_TOOLS), PolicyEngine(rc.clock))

    result = run(gateway, conv.id, msg.id, UNLOCK).results[0]

    assert result.status == "error"
    assert result.content["data"]["code"] == "target_missing"
    assert account_of(owner_session, world.alice_account).status == "locked"
    assert audit_rows(owner_session) == []


def test_get_my_account_status_reports_only_the_verified_employee(owner_session, gateway):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, verified=world.alice, claimed=world.bob)
    msg = add_message(owner_session, conv.id)

    result = run(
        gateway, conv.id, msg.id, ToolCall("call_1", "get_my_account_status", "{}")
    ).results[0]

    assert result.content["data"] == {"account_status": "locked", "lock_reason": "failed_logins"}


def test_get_my_account_status_for_logged_in_but_unverified_asks_for_otp(owner_session, gateway):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, authenticated=world.alice)
    msg = add_message(owner_session, conv.id)

    result = run(
        gateway, conv.id, msg.id, ToolCall("call_1", "get_my_account_status", "{}")
    ).results[0]

    assert result.status == "needs_verification"
    assert result.content["data"] == {}
