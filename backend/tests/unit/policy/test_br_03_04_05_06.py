from datetime import timedelta

import pytest
from policy_fakes import (
    ALICE,
    BOB,
    NOW,
    clock,
    events_ago,
    make_ctx,
    make_state,
    reset,
    unlock,
    verified_ctx,
)

from helpdesk.policy.rules.base import RuleInput
from helpdesk.policy.rules.br_03_self_only import SelfOnlyRule
from helpdesk.policy.rules.br_04_security_hold import SecurityHoldRule
from helpdesk.policy.rules.br_05_privileged import PrivilegedAccountRule
from helpdesk.policy.rules.br_06_daily_limit import DailyLimitRule


def run(rule, action, ctx, state):
    return rule.evaluate(RuleInput(action, ctx, state, clock()))


ACCOUNT_ACTIONS = [reset, unlock]


@pytest.mark.parametrize("make", ACCOUNT_ACTIONS)
def test_br03_same_person_allowed(make):
    d = run(SelfOnlyRule(), make(ALICE), verified_ctx(ALICE), make_state())
    assert d is not None
    assert (d.outcome, d.rule_ids) == ("allow", ("BR-03",))


@pytest.mark.parametrize("make", ACCOUNT_ACTIONS)
def test_br03_other_person_denied(make):
    d = run(SelfOnlyRule(), make(BOB), verified_ctx(ALICE), make_state())
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "target_not_verified_employee")
    assert "chính chủ" in d.user_hint


def test_br03_missing_target_denied_when_someone_is_verified():
    d = run(SelfOnlyRule(), reset(None), verified_ctx(ALICE), make_state())
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "target_missing")


@pytest.mark.parametrize("target", [ALICE, None])
def test_br03_no_opinion_when_nobody_verified(target):
    assert run(SelfOnlyRule(), reset(target), make_ctx(), make_state()) is None


@pytest.mark.parametrize("make", ACCOUNT_ACTIONS)
@pytest.mark.parametrize(
    ("lock_reason", "outcome"),
    [(None, "allow"), ("failed_logins", "allow"), ("security_hold", "denied")],
)
def test_br04_lock_reason(make, lock_reason, outcome):
    s = make_state()
    s.add_account(ALICE, lock_reason=lock_reason)
    d = run(SecurityHoldRule(), make(ALICE), verified_ctx(), s)
    assert d is not None
    assert d.outcome == outcome
    if outcome == "denied":
        assert d.reason == "security_hold"


def test_br04_missing_account_denied():
    s = make_state()
    del s.accounts[ALICE]
    d = run(SecurityHoldRule(), reset(ALICE), verified_ctx(), s)
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "account_not_found")


@pytest.mark.parametrize("make", ACCOUNT_ACTIONS)
@pytest.mark.parametrize(("privileged", "outcome"), [(False, "allow"), (True, "denied")])
def test_br05_privileged(make, privileged, outcome):
    s = make_state()
    s.add_account(ALICE, is_privileged=privileged)
    d = run(PrivilegedAccountRule(), make(ALICE), verified_ctx(), s)
    assert d is not None
    assert d.outcome == outcome
    if privileged:
        assert d.reason == "privileged_account"


@pytest.mark.parametrize(
    ("count", "outcome"), [(0, "allow"), (2, "allow"), (3, "denied"), (4, "denied")]
)
def test_br06_limit_boundary(count, outcome):
    s = make_state()
    s.self_service[ALICE] = events_ago(*[timedelta(hours=1)] * count)
    d = run(DailyLimitRule(), reset(ALICE), verified_ctx(), s)
    assert d is not None
    assert d.outcome == outcome
    assert ("self_service", NOW - timedelta(hours=24)) in s.since_args
    if outcome == "denied":
        assert d.reason == "daily_self_service_limit"


def test_br06_window_edges():
    s = make_state()
    s.self_service[ALICE] = events_ago(
        timedelta(hours=1), timedelta(hours=2), timedelta(hours=24, seconds=1)
    )
    d = run(DailyLimitRule(), reset(ALICE), verified_ctx(), s)
    assert d is not None
    assert d.outcome == "allow"
    s.self_service[ALICE] = events_ago(timedelta(hours=1), timedelta(hours=2), timedelta(hours=24))
    d = run(DailyLimitRule(), unlock(ALICE), verified_ctx(), s)
    assert d is not None
    assert d.outcome == "denied"
