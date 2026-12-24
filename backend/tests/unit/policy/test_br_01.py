from datetime import timedelta

from policy_fakes import (
    ALICE,
    NOW,
    clock,
    make_ctx,
    make_state,
    reset,
    unlock,
    verified_ctx,
)

from helpdesk.policy.rules.base import RuleInput
from helpdesk.policy.rules.br_01_verified_identity import VerifiedIdentityRule


def run(action, ctx):
    return VerifiedIdentityRule().evaluate(RuleInput(action, ctx, make_state(), clock()))


def test_a_verification_is_valid_for_fifteen_minutes():
    ages = {
        timedelta(0): "allow",
        timedelta(minutes=15): "allow",
        timedelta(minutes=15, seconds=1): "needs_verification",
        timedelta(seconds=-1): "needs_verification",  # verified in the future
    }
    for action in (reset(), unlock()):
        for age, outcome in ages.items():
            d = run(action, verified_ctx(age=age))
            assert d is not None
            assert (d.outcome, d.rule_ids) == (outcome, ("BR-01",)), age


def test_without_a_complete_verification_it_is_asked_for():
    logged_in = make_ctx(authenticated_employee_id=ALICE, identity_level="authenticated")
    for ctx in (
        make_ctx(),
        logged_in,
        make_ctx(verified_employee_id=ALICE, verified_at=None),
        make_ctx(verified_employee_id=ALICE, verified_at=NOW.replace(tzinfo=None)),
    ):
        d = run(reset(), ctx)
        assert d is not None
        assert d.outcome == "needs_verification", ctx
