import pytest

from helpdesk.policy.engine import PolicyEngine
from helpdesk.policy.rules.base import RuleInput
from helpdesk.policy.rules.br_09_execution_integrity import ExecutionIntegrityRule

from .fakes import ALICE, OWNER, clock, decide, execute, make_ctx, make_state, system_ctx


def run(action, ctx, state):
    return ExecutionIntegrityRule().evaluate(RuleInput(action, ctx, state, clock()))


def state_with(status="approved", **kw):
    s = make_state()
    s.add_resource("R1")
    s.add_approval(status=status, **kw)
    return s


def test_approved_untouched_approval_on_system_channel_is_allowed():
    d = run(execute(), system_ctx(), state_with())
    assert d is not None
    assert (d.outcome, d.rule_ids) == ("allow", ("BR-09",))


@pytest.mark.parametrize(
    "status", ["pending", "rejected", "expired", "executed", "execution_failed"]
)
def test_approval_that_is_not_approved_is_refused(status):
    d = run(execute(), system_ctx(), state_with(status))
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "approval_not_approved")


def test_parameters_changed_after_creation_are_refused():
    s = state_with()
    stored = s.approvals[1]
    s.approvals[1] = type(stored)(
        stored.id,
        stored.requester_id,
        stored.approver_id,
        stored.status,
        stored.action_type,
        {**stored.action_params, "beneficiary_account_id": 999},
        stored.action_hash,
    )
    d = run(execute(), system_ctx(), s)
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "approval_params_changed")


def test_missing_approval_is_refused():
    d = run(execute(77), system_ctx(), state_with())
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "approval_not_found")


def test_resource_that_no_longer_exists_is_refused():
    s = state_with()
    s.resources.pop("R1")
    d = run(execute(), system_ctx(), s)
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "resource_not_found")


@pytest.mark.parametrize("channel", ["agent", "portal"])
def test_only_the_system_channel_may_execute(channel):
    ctx = make_ctx(channel=channel, authenticated_employee_id=OWNER, actor_employee_id=OWNER)
    d = run(execute(), ctx, state_with())
    assert d is not None
    assert (d.outcome, d.reason) == ("denied", "execution_not_system")


def test_rule_ignores_other_actions():
    rule = ExecutionIntegrityRule()
    assert rule.applies_to(execute()) and not rule.applies_to(decide())
    assert rule.kind == "invariant"


def test_default_engine_blocks_execution_of_a_pending_approval():
    d = PolicyEngine(clock()).check(execute(), system_ctx(), state_with("pending"))
    assert d.outcome == "denied"
    assert "BR-09" in d.rule_ids


def test_default_engine_allows_clean_execution():
    s = state_with(requester=ALICE)
    d = PolicyEngine(clock()).check(execute(), system_ctx(), s)
    assert (d.outcome, d.rule_ids) == ("allow", ("BR-08", "BR-09", "BR-13"))
