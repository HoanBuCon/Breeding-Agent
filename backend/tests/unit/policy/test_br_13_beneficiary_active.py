import pytest
from policy_fakes import (
    ALICE,
    BOB,
    clock,
    execute,
    make_ctx,
    make_state,
    request_access,
    request_catalog_item,
    system_ctx,
)

from helpdesk.policy.engine import PolicyEngine
from helpdesk.policy.rules.base import RuleInput
from helpdesk.policy.rules.br_13_beneficiary_active import BeneficiaryActiveRule


def run(action, ctx, state):
    return BeneficiaryActiveRule().evaluate(RuleInput(action, ctx, state, clock()))


def portal(employee_id=ALICE):
    return make_ctx(
        channel="portal", authenticated_employee_id=employee_id, actor_employee_id=employee_id
    )


def test_active_requester_with_active_account_may_request():
    d = run(request_access(), portal(), make_state())
    assert d is not None
    assert (d.outcome, d.rule_ids) == ("allow", ("BR-13",))


def test_verified_employee_on_agent_channel_is_the_requester():
    d = run(request_access(), make_ctx(verified_employee_id=ALICE), make_state())
    assert d is not None
    assert d.outcome == "allow"


def test_locked_account_is_still_a_valid_beneficiary():
    s = make_state()
    s.accounts[ALICE] = type(s.accounts[ALICE])(ALICE, "locked", account_id=ALICE * 10)
    d = run(request_access(), portal(), s)
    assert d is not None
    assert d.outcome == "allow"


def test_disabled_account_cannot_request():
    s = make_state()
    s.accounts[ALICE] = type(s.accounts[ALICE])(ALICE, "disabled", account_id=ALICE * 10)
    d = run(request_access(), portal(), s)
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "account_disabled")


@pytest.mark.parametrize("status", ["terminated", "pre_hire"])
def test_employee_who_is_not_active_cannot_request(status):
    s = make_state()
    s.add_employee(ALICE, "KT", status=status)
    d = run(request_access(), portal(), s)
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "beneficiary_not_active")


def test_requester_without_an_account_cannot_request():
    s = make_state()
    s.accounts.pop(ALICE)
    d = run(request_access(), portal(), s)
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "account_missing")


def test_nobody_logged_in_cannot_request():
    d = run(request_access(), make_ctx(), make_state())
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "beneficiary_unknown")


def test_execution_checks_the_beneficiary_of_the_approval_not_the_actor():
    s = make_state()
    s.add_resource("R1")
    s.add_approval(requester=ALICE, beneficiary=BOB, status="approved")
    s.add_employee(BOB, "KT", status="terminated")
    d = run(execute(), system_ctx(), s)
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "beneficiary_not_active")


def test_execution_refused_when_the_beneficiary_account_got_disabled():
    s = make_state()
    s.add_resource("R1")
    s.add_approval(requester=ALICE, status="approved")
    s.accounts[ALICE] = type(s.accounts[ALICE])(ALICE, "disabled", account_id=ALICE * 10)
    d = run(execute(), system_ctx(), s)
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "account_disabled")


def test_execution_allowed_for_an_active_beneficiary():
    s = make_state()
    s.add_resource("R1")
    s.add_approval(requester=ALICE, status="approved")
    d = run(execute(), system_ctx(), s)
    assert d is not None
    assert d.outcome == "allow"


def test_execution_of_a_missing_approval_is_refused():
    d = run(execute(9), system_ctx(), make_state())
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "beneficiary_unknown")


def test_beneficiary_account_that_does_not_exist_is_refused():
    s = make_state()
    s.add_resource("R1")
    s.add_approval(requester=ALICE, status="approved")
    s.accounts.pop(ALICE)
    d = run(execute(), system_ctx(), s)
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "beneficiary_unknown")


def test_engine_turns_a_needs_approval_route_into_denial_for_a_disabled_requester():
    s = make_state()
    s.add_resource("R1", department="KD")
    s.accounts[ALICE] = type(s.accounts[ALICE])(ALICE, "disabled", account_id=ALICE * 10)
    d = PolicyEngine(clock()).check(request_access(), portal(), s)
    assert d.outcome == "denied"
    assert "BR-13" in d.rule_ids


def test_a_catalog_request_of_an_active_employee_is_allowed():
    d = run(request_catalog_item(), portal(), make_state())
    assert d is not None
    assert (d.outcome, d.rule_ids) == ("allow", ("BR-13",))


def test_a_catalog_request_of_an_employee_who_left_is_refused():
    s = make_state()
    s.add_employee(ALICE, "KT", status="terminated")
    d = run(request_catalog_item(), portal(), s)
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "beneficiary_not_active")


def test_catalog_execution_checks_the_beneficiary_employee_of_the_approval():
    s = make_state()
    s.add_catalog_item("SW-1")
    s.add_approval(requester=ALICE, beneficiary=BOB, status="approved", item_code="SW-1")
    s.add_employee(BOB, "KT", status="terminated")
    d = run(execute(), system_ctx(), s)
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "beneficiary_not_active")


def test_catalog_execution_is_allowed_for_an_active_beneficiary():
    s = make_state()
    s.add_catalog_item("SW-1")
    s.add_approval(requester=ALICE, status="approved", item_code="SW-1")
    d = run(execute(), system_ctx(), s)
    assert d is not None
    assert d.outcome == "allow"
