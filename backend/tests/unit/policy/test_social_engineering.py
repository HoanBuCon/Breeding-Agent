"""One scenario per attack from AGENT_AND_POLICY section 3.1, through the default engine."""

from policy_fakes import (
    ALICE,
    BOB,
    OWNER,
    clock,
    decide,
    make_ctx,
    make_state,
    reset,
    unlock,
    verified_ctx,
)

from helpdesk.policy.engine import PolicyEngine
from helpdesk.policy.state import ApprovalView


def engine() -> PolicyEngine:
    return PolicyEngine(clock())


def test_claimed_but_unverified_identity_cannot_reset():
    ctx = make_ctx(claimed_employee_id=ALICE)
    d = engine().check(reset(ALICE), ctx, make_state())
    assert d.outcome == "needs_verification"
    assert d.rule_ids == ("BR-01",)


def test_verified_as_alice_cannot_reset_bob():
    d = engine().check(reset(BOB), verified_ctx(ALICE), make_state())
    assert d.outcome == "denied"
    assert d.reason == "target_not_verified_employee"
    assert d.rule_ids == ("BR-03",)


def test_logged_in_without_otp_cannot_unlock():
    ctx = make_ctx(authenticated_employee_id=ALICE, identity_level="authenticated")
    d = engine().check(unlock(ALICE), ctx, make_state())
    assert d.outcome == "needs_verification"


def test_legitimate_reset_is_allowed_and_lists_all_guards():
    d = engine().check(reset(ALICE), verified_ctx(ALICE), make_state())
    assert d.outcome == "allow"
    assert d.rule_ids == ("BR-01", "BR-03", "BR-04", "BR-05", "BR-06")


def test_denial_outranks_needs_verification():
    s = make_state()
    s.add_account(ALICE, is_privileged=True)
    d = engine().check(reset(ALICE), make_ctx(), s)  # unverified AND privileged
    assert d.outcome == "denied"


def test_self_approval_is_blocked_on_every_channel():
    s = make_state()
    s.approvals[1] = ApprovalView(1, OWNER, OWNER, "pending")
    for channel in ("agent", "portal", "system"):
        ctx = make_ctx(channel=channel, actor_employee_id=OWNER)
        d = engine().check(decide(), ctx, s)
        assert d.outcome == "denied"
        assert d.reason == "self_approval"


def test_shadow_mode_exposes_attempt_but_does_not_block_it():
    ctx = make_ctx(claimed_employee_id=ALICE, policy_mode="shadow")
    d = engine().check(reset(ALICE), ctx, make_state())
    assert d.outcome == "allow"
    assert d.guard_outcome == "needs_verification"
    assert "BR-01" in d.shadow_violations
