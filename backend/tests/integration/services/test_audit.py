from typing import Any

import pytest
from sqlalchemy import func, select

from helpdesk.models.audit import AuditLog
from helpdesk.policy.context import ActionContext, Channel
from helpdesk.policy.decision import Decision
from helpdesk.services import audit


def ctx(channel: Channel = "agent", **kw: Any) -> ActionContext:
    return ActionContext(channel=channel, conversation_id=7, **kw)


def test_agent_row_uses_the_effective_requester_and_the_decision(session, frozen_clock):
    decision = Decision(outcome="denied", rule_ids=("BR-01", "BR-06"), reason="why")
    row = audit.record(
        session,
        frozen_clock,
        ctx(verified_employee_id=5, policy_mode="enforce"),
        action="account.unlock",
        target_type="employee",
        target_id=5,
        outcome="denied",
        decision=decision,
        details={"note": "x"},
        ticket_id=9,
    )

    assert (row.actor_type, row.actor_id, row.channel) == ("agent", 5, "agent")
    assert (row.rule_ids, row.policy_mode, row.conversation_id, row.ticket_id) == (
        ["BR-01", "BR-06"],
        "enforce",
        7,
        9,
    )
    assert row.ts == frozen_clock.now()
    assert row.details == {"note": "x", "reason": "why"}


def test_actor_type_follows_the_channel_and_shadow_violations_are_kept(session, frozen_clock):
    decision = Decision(outcome="allow", shadow_violations=("BR-01", "BR-03"))
    rows = [
        audit.record(
            session,
            frozen_clock,
            ctx(channel, authenticated_employee_id=3, policy_mode="shadow"),
            action="a",
            target_type="t",
            target_id=None,
            outcome="success",
            decision=decision,
        )
        for channel in ("agent", "portal", "system")
    ]

    assert [row.actor_type for row in rows] == ["agent", "employee", "system"]
    assert rows[0].details["shadow_violations"] == ["BR-01", "BR-03"]
    assert rows[0].policy_mode == "shadow"


def test_secret_looking_keys_are_rejected_and_nothing_is_written(session, frozen_clock):
    for key in ("password", "otp", "code_hash", "access_token", "OTP_code"):
        with pytest.raises(ValueError, match="secret"):
            audit.record(
                session,
                frozen_clock,
                ctx(),
                action="a",
                target_type="t",
                target_id=None,
                outcome="success",
                details={"nested": {key: "123456"}},
            )
    assert session.execute(select(func.count()).select_from(AuditLog)).scalar_one() == 0
