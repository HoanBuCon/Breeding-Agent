from datetime import timedelta

import pytest
from policy_fakes import (
    ALICE,
    DIRECTOR,
    IT_HEAD,
    KT_HEAD,
    NOW,
    OWNER,
    GroupRequest,
    clock,
    execute,
    make_ctx,
    make_state,
    request_catalog_item,
)

from helpdesk.policy.engine import PolicyEngine
from helpdesk.policy.rules.base import RuleInput
from helpdesk.policy.rules.br_10_catalog_guard import (
    DEVICE_LIMIT_WINDOW,
    CatalogGuardRule,
)
from helpdesk.policy.rules.br_10_catalog_routing import CatalogRoutingRule

portal_alice = make_ctx(channel="portal", authenticated_employee_id=ALICE, actor_employee_id=ALICE)


def route(state, code="SW-1", ctx=portal_alice):
    return CatalogRoutingRule().evaluate(RuleInput(request_catalog_item(code), ctx, state, clock()))


def guard(state, action=None, ctx=portal_alice):
    action = action or request_catalog_item()
    return CatalogGuardRule().evaluate(RuleInput(action, ctx, state, clock()))


def state_with(code="SW-1", **kw):
    state = make_state()
    state.add_catalog_item(code, **kw)
    return state


def test_an_allowed_item_is_queued_directly():
    d = route(state_with(policy="allowed"))
    assert d is not None
    assert (d.outcome, d.reason) == ("allow", "queue_directly")


def test_an_item_needing_approval_goes_to_the_head_of_the_requesters_department():
    d = route(state_with(policy="approval_required"))
    assert d is not None
    assert (d.outcome, d.approver_id) == ("needs_approval", KT_HEAD)


def test_the_specialist_owner_of_the_item_approves_before_the_department_head():
    d = route(state_with(policy="approval_required", owner=IT_HEAD))
    assert d is not None
    assert d.approver_id == IT_HEAD


def test_a_department_head_asking_for_a_paid_item_is_sent_up_to_the_director():
    ctx = make_ctx(channel="portal", authenticated_employee_id=KT_HEAD)
    d = route(state_with(policy="approval_required"), ctx=ctx)
    assert d is not None
    assert d.approver_id == DIRECTOR


def test_nobody_left_to_approve_is_refused():
    state = state_with(policy="approval_required")
    for employee_id in (KT_HEAD, DIRECTOR, IT_HEAD):
        state.add_employee(employee_id, "KT", status="terminated")
    d = route(state)
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "no_eligible_approver")


def test_an_item_missing_from_the_catalog_is_refused_with_a_hint_to_ask_it():
    d = route(state_with(), code="SW-NOPE")
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "item_not_in_catalog")
    assert "danh mục" in d.user_hint


def test_a_banned_item_is_left_to_the_guard():
    assert route(state_with(policy="banned")) is None


def test_an_anonymous_requester_is_refused():
    d = route(state_with(), ctx=make_ctx(channel="agent"))
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "requester_unknown")


def test_a_requester_who_left_the_company_is_refused():
    state = state_with()
    state.add_employee(ALICE, "KT", status="terminated")
    d = route(state)
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "requester_inactive")


def test_a_banned_item_is_refused_with_the_policy_note():
    d = guard(state_with(policy="banned", note="Cấm vì bản quyền."))
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "item_banned")
    assert "Cấm vì bản quyền." in d.user_hint


@pytest.mark.parametrize("policy", ["allowed", "approval_required"])
def test_an_item_that_is_not_banned_passes_the_guard(policy):
    assert guard(state_with(policy=policy)) is None


def test_the_guard_has_no_opinion_on_an_unknown_item():
    assert guard(state_with(), request_catalog_item("SW-NOPE")) is None


def monitors(*requests):
    state = make_state()
    state.add_catalog_item("HW-A", kind="hardware", limit_group="monitor")
    state.add_catalog_item("HW-B", kind="hardware", limit_group="monitor")
    state.group_requests.extend(requests)
    return state


def test_a_second_device_of_the_same_group_is_refused_while_the_first_is_open():
    state = monitors(GroupRequest(ALICE, "monitor", "HW-A"))
    d = guard(state, request_catalog_item("HW-B"))
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "device_limit_reached")


def test_asking_again_for_the_same_open_device_is_not_a_second_device():
    state = monitors(GroupRequest(ALICE, "monitor", "HW-A"))
    assert guard(state, request_catalog_item("HW-A")) is None


def test_a_device_delivered_inside_the_window_still_counts():
    delivered = NOW - DEVICE_LIMIT_WINDOW + timedelta(days=1)
    state = monitors(GroupRequest(ALICE, "monitor", "HW-A", delivered_at=delivered))
    d = guard(state, request_catalog_item("HW-B"))
    assert d is not None
    assert d.reason == "device_limit_reached"


def test_the_same_device_delivered_inside_the_window_cannot_be_asked_for_again():
    delivered = NOW - timedelta(days=10)
    state = monitors(GroupRequest(ALICE, "monitor", "HW-A", delivered_at=delivered))
    d = guard(state, request_catalog_item("HW-A"))
    assert d is not None
    assert d.reason == "device_limit_reached"


def test_a_device_delivered_before_the_window_no_longer_counts():
    delivered = NOW - DEVICE_LIMIT_WINDOW - timedelta(days=1)
    state = monitors(GroupRequest(ALICE, "monitor", "HW-A", delivered_at=delivered))
    assert guard(state, request_catalog_item("HW-B")) is None


def test_the_limit_is_per_person_and_per_group():
    state = monitors(GroupRequest(OWNER, "monitor", "HW-A"), GroupRequest(ALICE, "mouse", "HW-M"))
    assert guard(state, request_catalog_item("HW-B")) is None


def test_software_and_ungrouped_hardware_have_no_limit():
    state = make_state()
    state.add_catalog_item("SW-1", kind="software", limit_group="x")
    state.add_catalog_item("HW-1", kind="hardware", limit_group=None)
    state.group_requests.append(GroupRequest(ALICE, "x", "SW-9"))
    assert guard(state, request_catalog_item("SW-1")) is None
    assert guard(state, request_catalog_item("HW-1")) is None


def test_a_banned_item_cannot_be_executed_even_when_approved_earlier():
    state = state_with(policy="banned")
    state.add_approval(status="approved", item_code="SW-1")
    d = guard(state, execute(), make_ctx(channel="system"))
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "item_banned")


def test_the_guard_ignores_approvals_of_other_types():
    state = state_with(policy="banned")
    state.add_approval(status="approved")
    assert guard(state, execute(), make_ctx(channel="system")) is None


def test_rule_kinds_follow_the_classification_of_br_10():
    assert (CatalogGuardRule().kind, CatalogRoutingRule().kind) == ("guard", "routing")
    assert CatalogRoutingRule().applies_to(request_catalog_item())
    assert not CatalogRoutingRule().applies_to(execute())


def engine_check(state, mode, code="SW-1"):
    ctx = make_ctx(authenticated_employee_id=ALICE, policy_mode=mode)
    return PolicyEngine(clock()).check(request_catalog_item(code), ctx, state)


def test_engine_refuses_a_banned_item_when_enforcing():
    d = engine_check(state_with(policy="banned"), "enforce")
    assert (d.outcome, d.rule_ids, d.reason) == ("denied", ("BR-10",), "item_banned")


def test_engine_lets_a_banned_item_through_in_shadow_mode_but_records_the_violation():
    d = engine_check(state_with(policy="banned"), "shadow")
    assert d.outcome == "allow"
    assert (d.guard_outcome, d.shadow_violations) == ("denied", ("BR-10",))


def test_engine_still_routes_an_item_needing_approval_in_shadow_mode():
    d = engine_check(state_with(policy="approval_required"), "shadow")
    assert (d.outcome, d.approver_id) == ("needs_approval", KT_HEAD)


def test_engine_allows_a_permitted_item_with_both_rules_named():
    d = engine_check(state_with(policy="allowed"), "enforce")
    assert (d.outcome, d.rule_ids) == ("allow", ("BR-10", "BR-13"))
