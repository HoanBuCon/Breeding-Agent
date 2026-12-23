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
    start_verification,
)

from helpdesk.policy.rules.base import RuleInput
from helpdesk.policy.rules.br_02_otp_limits import (
    CONVERSATION_CODES_LIMIT,
    EMPLOYEE_CODES_PER_WINDOW,
    OWNER_FAILURES_LOCK,
    SOURCE_CODES_PER_WINDOW,
    SOURCE_FAILURES_PER_WINDOW,
    WINDOW,
    OtpLimitsRule,
)

HOUR = timedelta(hours=1)


def run(action, ctx, state):
    return OtpLimitsRule().evaluate(RuleInput(action, ctx, state, clock()))


def test_constants():
    assert (CONVERSATION_CODES_LIMIT, SOURCE_CODES_PER_WINDOW, SOURCE_FAILURES_PER_WINDOW) == (
        2,
        3,
        5,
    )
    assert (3, 5, timedelta(hours=24)) == (EMPLOYEE_CODES_PER_WINDOW, OWNER_FAILURES_LOCK, WINDOW)


def test_fresh_requester_is_allowed():
    d = run(start_verification(), make_ctx(), make_state())
    assert d is not None
    assert d.outcome == "allow"
    assert d.rule_ids == ("BR-02",)


@pytest.mark.parametrize(("count", "outcome"), [(1, "allow"), (2, "denied"), (3, "denied")])
def test_conversation_limit(count, outcome):
    s = make_state()
    s.conversation_otps[1] = count
    d = run(start_verification(), make_ctx(conversation_id=1), s)
    assert d is not None
    assert d.outcome == outcome
    if outcome == "denied":
        assert d.reason == "conversation_otp_limit"


@pytest.mark.parametrize(("count", "outcome"), [(2, "allow"), (3, "denied"), (4, "denied")])
def test_source_code_limit(count, outcome):
    s = make_state()
    s.source_otps["src-1"] = events_ago(*[HOUR] * count)
    d = run(start_verification(), make_ctx(), s)
    assert d is not None
    assert d.outcome == outcome
    if outcome == "denied":
        assert d.reason == "source_otp_limit"


@pytest.mark.parametrize(("count", "outcome"), [(4, "allow"), (5, "denied")])
def test_source_failure_limit(count, outcome):
    s = make_state()
    s.source_failures["src-1"] = events_ago(*[HOUR] * count)
    d = run(start_verification(), make_ctx(), s)
    assert d is not None
    assert d.outcome == outcome
    if outcome == "denied":
        assert d.reason == "source_failure_limit"


@pytest.mark.parametrize(("count", "outcome"), [(2, "allow"), (3, "denied")])
def test_employee_bombing_limit(count, outcome):
    s = make_state()
    s.employee_otps[ALICE] = events_ago(*[HOUR] * count)
    d = run(start_verification(ALICE), make_ctx(), s)
    assert d is not None
    assert d.outcome == outcome
    if outcome == "denied":
        assert d.reason == "employee_otp_limit"


def test_employee_limit_does_not_hit_other_employee():
    s = make_state()
    s.employee_otps[ALICE] = events_ago(HOUR, HOUR, HOUR)
    d = run(start_verification(BOB), make_ctx(), s)
    assert d is not None
    assert d.outcome == "allow"


def test_window_is_24h_and_since_is_passed():
    s = make_state()
    # Two inside, one just outside the window: not enough to deny.
    s.source_otps["src-1"] = events_ago(
        HOUR, timedelta(hours=23, minutes=59), timedelta(hours=24, seconds=1)
    )
    d = run(start_verification(), make_ctx(), s)
    assert d is not None
    assert d.outcome == "allow"
    assert ("source_sent", NOW - timedelta(hours=24)) in s.since_args
    # An event exactly on the boundary counts (since is inclusive).
    s.source_otps["src-1"] = events_ago(HOUR, HOUR, timedelta(hours=24))
    d = run(start_verification(), make_ctx(), s)
    assert d is not None
    assert d.outcome == "denied"


@pytest.mark.parametrize(("count", "outcome"), [(4, "allow"), (5, "denied")])
def test_owner_lock_applies_to_logged_in_owner(count, outcome):
    s = make_state()
    s.owner_failures[ALICE] = events_ago(*[HOUR] * count)
    ctx = make_ctx(authenticated_employee_id=ALICE, identity_level="authenticated")
    d = run(start_verification(ALICE), ctx, s)
    assert d is not None
    assert d.outcome == outcome
    if outcome == "denied":
        assert d.reason == "verification_locked"
        assert ("owner_failures", NOW - timedelta(hours=24)) in s.since_args


def test_owner_lock_ignored_for_anonymous_requester():
    s = make_state()
    s.owner_failures[ALICE] = events_ago(*[HOUR] * 9)
    d = run(start_verification(ALICE), make_ctx(), s)
    assert d is not None
    assert d.outcome == "allow"  # the lock must not let a stranger lock the owner out


def test_unknown_employee_still_hits_source_limits():
    s = make_state()
    s.source_otps["src-1"] = events_ago(HOUR, HOUR, HOUR)
    d = run(start_verification(None), make_ctx(), s)
    assert d is not None
    assert d.outcome == "denied"
    assert d.reason == "source_otp_limit"


def test_unknown_employee_within_limits_is_allowed():
    d = run(start_verification(None), make_ctx(), make_state())
    assert d is not None
    assert d.outcome == "allow"


@pytest.mark.parametrize("source_key", ["", "   "])
def test_empty_source_key_is_denied(source_key):
    d = run(start_verification(), make_ctx(source_key=source_key), make_state())
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "source_unidentified")


def test_logged_in_user_may_only_verify_themselves():
    ctx = make_ctx(authenticated_employee_id=ALICE, identity_level="authenticated")
    for target in (BOB, None):
        d = run(start_verification(target), ctx, make_state())
        assert d is not None
        assert (d.outcome, d.reason) == ("denied", "verify_self_only")
    d = run(start_verification(ALICE), ctx, make_state())
    assert d is not None
    assert d.outcome == "allow"


def test_hint_never_reveals_whether_employee_exists():
    # Same hint whether the limit hit is per source, per conversation or per employee.
    hints = set()
    s = make_state()
    s.employee_otps[ALICE] = events_ago(HOUR, HOUR, HOUR)
    d = run(start_verification(ALICE), make_ctx(), s)
    assert d is not None
    hints.add(d.user_hint)
    s2 = make_state()
    s2.source_otps["src-1"] = events_ago(HOUR, HOUR, HOUR)
    d = run(start_verification(None), make_ctx(), s2)
    assert d is not None
    hints.add(d.user_hint)
    assert len(hints) == 1
    assert "nhân viên" not in hints.pop().lower()


def test_conversation_missing_is_denied():
    d = run(start_verification(), make_ctx(conversation_id=None), make_state())
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "conversation_unknown")
