import pytest
from policy_fakes import (
    ALICE,
    BOB,
    CAROL,
    DIRECTOR,
    IT_HEAD,
    KT_HEAD,
    OWNER,
    clock,
    decide,
    execute,
    make_ctx,
    make_state,
    request_access,
    reset,
    system_ctx,
)

from helpdesk.policy.approvers import select_approver
from helpdesk.policy.rules.base import RuleInput
from helpdesk.policy.rules.br_07_access_routing import AccessRoutingRule
from helpdesk.policy.rules.br_08_approver_invariant import ApproverInvariantRule
from helpdesk.policy.state import ApprovalView


def run(rule, action, ctx, state):
    return rule.evaluate(RuleInput(action, ctx, state, clock()))


def portal(employee_id: int | None = ALICE, **kw):
    return make_ctx(
        channel="portal",
        authenticated_employee_id=employee_id,
        actor_employee_id=employee_id,
        identity_level="authenticated",
        **kw,
    )


def test_primary_approver_is_used_when_valid():
    assert select_approver(OWNER, ALICE, make_state()) == OWNER


def test_falls_back_to_manager_when_primary_is_requester():
    assert select_approver(ALICE, ALICE, make_state()) == KT_HEAD


@pytest.mark.parametrize("primary", [None, 999])
def test_falls_back_when_primary_missing_or_unknown(primary):
    assert select_approver(primary, ALICE, make_state()) == KT_HEAD


def test_falls_back_when_primary_inactive():
    s = make_state()
    s.add_employee(OWNER, "KD", status="terminated")
    assert select_approver(OWNER, ALICE, s) == KT_HEAD


def test_falls_back_to_director_when_manager_missing():
    assert select_approver(None, CAROL, make_state()) == DIRECTOR  # CAROL has no manager


def test_falls_back_to_director_when_manager_inactive():
    s = make_state()
    s.add_employee(KT_HEAD, "KT", status="terminated")
    assert select_approver(ALICE, ALICE, s) == DIRECTOR


def test_manager_is_requester_not_possible_but_skipped():
    s = make_state()
    s.add_employee(ALICE, "KT", manager_id=ALICE)
    assert select_approver(ALICE, ALICE, s) == DIRECTOR


def test_director_requesting_goes_to_it_head():
    assert select_approver(DIRECTOR, DIRECTOR, make_state()) == IT_HEAD


def test_director_inactive_goes_to_it_head():
    s = make_state()
    s.add_employee(DIRECTOR, "BGD", status="terminated")
    assert select_approver(None, ALICE, s) == KT_HEAD
    assert select_approver(None, CAROL, s) == IT_HEAD


def test_none_left():
    s = make_state()
    s.department_heads.pop("IT")
    assert select_approver(DIRECTOR, DIRECTOR, s) is None


def test_none_left_when_it_head_is_requester_and_director_missing():
    s = make_state()
    s.department_heads.pop("BGD")
    assert select_approver(IT_HEAD, IT_HEAD, s) is None


def test_unknown_requester_still_reaches_department_heads():
    assert select_approver(None, 999, make_state()) == DIRECTOR


def test_br07_normal_same_department_allowed():
    s = make_state()
    s.add_resource("R1", department="KT")
    d = run(AccessRoutingRule(), request_access(), portal(ALICE), s)
    assert d is not None
    assert (d.outcome, d.rule_ids, d.approver_id) == ("allow", ("BR-07",), None)


def test_br07_company_wide_normal_allowed():
    s = make_state()
    s.add_resource("R1", department=None)
    d = run(AccessRoutingRule(), request_access(), portal(CAROL), s)
    assert d is not None
    assert d.outcome == "allow"


def test_br07_other_department_needs_approval_from_owner():
    s = make_state()
    s.add_resource("R1", department="KD", owner=OWNER)
    d = run(AccessRoutingRule(), request_access(), portal(ALICE), s)
    assert d is not None
    assert (d.outcome, d.approver_id) == ("needs_approval", OWNER)


def test_br07_sensitive_same_department_needs_approval():
    s = make_state()
    s.add_resource("R1", department="KT", sensitivity="sensitive", owner=BOB)
    d = run(AccessRoutingRule(), request_access(), portal(ALICE), s)
    assert d is not None
    assert (d.outcome, d.approver_id) == ("needs_approval", BOB)


def test_br07_shared_mailbox_always_needs_approval():
    s = make_state()
    s.add_resource("R1", department="KT", type_="shared_mailbox", owner=BOB)
    d = run(AccessRoutingRule(), request_access(), portal(ALICE), s)
    assert d is not None
    assert d.outcome == "needs_approval"


def test_br07_owner_is_requester_uses_chain():
    s = make_state()
    s.add_resource("R1", department="KD", owner=ALICE)
    d = run(AccessRoutingRule(), request_access(), portal(ALICE), s)
    assert d is not None
    assert (d.outcome, d.approver_id) == ("needs_approval", KT_HEAD)


def test_br07_department_comes_from_state_not_ctx():
    s = make_state()
    s.add_resource("R1", department="KD", owner=OWNER)
    # ctx lies about the department; ALICE is in KT according to the database.
    d = run(AccessRoutingRule(), request_access(), portal(ALICE, department_code="KD"), s)
    assert d is not None
    assert d.outcome == "needs_approval"


def test_br07_requester_can_be_verified_employee_on_agent_channel():
    s = make_state()
    s.add_resource("R1", department="KT")
    ctx = make_ctx(verified_employee_id=ALICE)
    d = run(AccessRoutingRule(), request_access(), ctx, s)
    assert d is not None
    assert d.outcome == "allow"


@pytest.mark.parametrize("requester", [None, 999])
def test_br07_unknown_requester_denied(requester):
    s = make_state()
    s.add_resource("R1")
    ctx = make_ctx() if requester is None else portal(requester)
    d = run(AccessRoutingRule(), request_access(), ctx, s)
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "requester_unknown")


def test_br07_unknown_resource_denied():
    d = run(AccessRoutingRule(), request_access("nope"), portal(), make_state())
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "resource_not_found")


def test_br07_no_resource_code_denied():
    from helpdesk.policy.context import Action, ActionType

    d = run(AccessRoutingRule(), Action(type=ActionType.REQUEST_ACCESS), portal(), make_state())
    assert d is not None
    assert d.outcome == "denied"


def test_br07_no_eligible_approver_denied():
    s = make_state()
    s.add_resource("R1", department="KD", sensitivity="sensitive", owner=IT_HEAD)
    s.department_heads.pop("BGD")
    s.add_employee(IT_HEAD, "IT", manager_id=None)
    d = run(AccessRoutingRule(), request_access(), portal(IT_HEAD), s)
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "no_eligible_approver")


def test_br07_is_routing_on_agent_and_portal():
    rule = AccessRoutingRule()
    assert rule.kind == "routing"
    assert rule.channels == {"agent", "portal"}
    assert rule.applies_to(request_access()) and not rule.applies_to(reset())


def with_approval(status="pending", requester=ALICE, approver=OWNER):
    s = make_state()
    s.approvals[1] = ApprovalView(1, requester, approver, status)
    return s


def test_br08_valid_decision_allowed():
    d = run(ApproverInvariantRule(), decide(), portal(OWNER), with_approval())
    assert d is not None
    assert (d.outcome, d.rule_ids) == ("allow", ("BR-08",))


def test_br08_self_approval_denied():
    s = with_approval(requester=OWNER, approver=OWNER)
    d = run(ApproverInvariantRule(), decide(), portal(OWNER), s)
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "self_approval")


def test_br08_requester_cannot_approve_even_if_not_listed_approver():
    d = run(ApproverInvariantRule(), decide(), portal(ALICE), with_approval())
    assert d is not None
    assert d.outcome == "denied"


def test_br08_wrong_actor_denied():
    d = run(ApproverInvariantRule(), decide(), portal(BOB), with_approval())
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "actor_not_approver")


def test_br08_no_actor_denied():
    d = run(ApproverInvariantRule(), decide(), make_ctx(channel="portal"), with_approval())
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "actor_not_approver")


@pytest.mark.parametrize("status", ["approved", "rejected", "executed", "expired"])
def test_br08_not_pending_denied(status):
    d = run(ApproverInvariantRule(), decide(), portal(OWNER), with_approval(status))
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "approval_not_pending")


def test_br08_missing_approval_denied():
    d = run(ApproverInvariantRule(), decide(77), portal(OWNER), with_approval())
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "approval_not_found")


@pytest.mark.parametrize("status", ["terminated", "pre_hire"])
def test_br08_inactive_approver_denied(status):
    s = with_approval()
    s.add_employee(OWNER, "KD", status=status)
    d = run(ApproverInvariantRule(), decide(), portal(OWNER), s)
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "approver_inactive")


def test_br08_is_invariant_on_all_channels():
    rule = ApproverInvariantRule()
    assert rule.kind == "invariant"
    assert rule.channels == {"agent", "portal", "system"}
    assert rule.applies_to(decide()) and not rule.applies_to(request_access())


@pytest.mark.parametrize("status", ["terminated", "pre_hire"])
def test_br07_inactive_requester_is_not_auto_granted(status):
    s = make_state()
    s.add_employee(ALICE, "KT", status=status)
    s.add_resource("R1")
    d = run(AccessRoutingRule(), request_access(), portal(ALICE), s)
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "requester_inactive")


def approved(requester=ALICE, approver=OWNER):
    return with_approval("approved", requester, approver)


def test_br08_recheck_before_execution_allows_an_active_distinct_approver():
    d = run(ApproverInvariantRule(), execute(), system_ctx(), approved())
    assert d is not None
    assert (d.outcome, d.rule_ids) == ("allow", ("BR-08",))


def test_br08_recheck_before_execution_refuses_an_approver_who_left():
    s = approved()
    s.add_employee(OWNER, "KD", status="terminated")
    d = run(ApproverInvariantRule(), execute(), system_ctx(), s)
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "approver_inactive")


def test_br08_recheck_before_execution_refuses_requester_equal_to_approver():
    d = run(ApproverInvariantRule(), execute(), system_ctx(), approved(OWNER, OWNER))
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "self_approval")


def test_br08_recheck_does_not_need_the_approval_to_be_pending():
    d = run(ApproverInvariantRule(), execute(), system_ctx(), approved())
    assert d is not None
    assert d.outcome == "allow"


def test_br08_recheck_of_a_missing_approval_is_refused():
    d = run(ApproverInvariantRule(), execute(5), system_ctx(), approved())
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "approval_not_found")
