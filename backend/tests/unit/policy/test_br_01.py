from datetime import timedelta

import pytest
from policy_fakes import (
    ALICE,
    NOW,
    clock,
    decide,
    make_ctx,
    make_state,
    request_access,
    reset,
    start_verification,
    unlock,
    verified_ctx,
)

from helpdesk.policy.rules.base import RuleInput
from helpdesk.policy.rules.br_01_verified_identity import MAX_VERIFICATION_AGE, VerifiedIdentityRule


def run(action, ctx):
    return VerifiedIdentityRule().evaluate(RuleInput(action, ctx, make_state(), clock()))


def test_max_age_is_fifteen_minutes():
    assert timedelta(minutes=15) == MAX_VERIFICATION_AGE


@pytest.mark.parametrize("action", [reset(), unlock()])
@pytest.mark.parametrize(
    ("age", "outcome"),
    [
        (timedelta(0), "allow"),
        (timedelta(minutes=14, seconds=59), "allow"),
        (timedelta(minutes=15), "allow"),  # exactly 15:00 is still valid
        (timedelta(minutes=15, seconds=1), "needs_verification"),
        (timedelta(hours=3), "needs_verification"),
        (timedelta(seconds=-1), "needs_verification"),  # verified in the future
    ],
)
def test_verification_age_boundaries(action, age, outcome):
    d = run(action, verified_ctx(age=age))
    assert d is not None
    assert d.outcome == outcome
    assert d.rule_ids == ("BR-01",)


def test_expired_has_own_reason_and_vietnamese_hint():
    d = run(reset(), verified_ctx(age=timedelta(minutes=20)))
    assert d is not None
    assert d.reason == "verification_expired"
    assert "xác minh" in d.user_hint


def test_not_verified_at_all():
    d = run(reset(), make_ctx())
    assert d is not None
    assert (d.outcome, d.reason) == ("needs_verification", "identity_not_verified")


def test_logged_in_but_not_verified_is_not_enough():
    ctx = make_ctx(authenticated_employee_id=ALICE, identity_level="authenticated")
    d = run(reset(), ctx)
    assert d is not None
    assert d.outcome == "needs_verification"


def test_verified_id_without_timestamp_is_invalid():
    d = run(reset(), make_ctx(verified_employee_id=ALICE, verified_at=None))
    assert d is not None
    assert d.outcome == "needs_verification"


def test_naive_timestamp_is_invalid():
    ctx = make_ctx(verified_employee_id=ALICE, verified_at=NOW.replace(tzinfo=None))
    d = run(reset(), ctx)
    assert d is not None
    assert d.outcome == "needs_verification"


def test_applies_only_to_account_actions_on_agent_channel():
    rule = VerifiedIdentityRule()
    assert rule.applies_to(reset()) and rule.applies_to(unlock())
    assert not any(rule.applies_to(a) for a in (decide(), request_access(), start_verification()))
    assert rule.channels == {"agent"}
