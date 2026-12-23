import pytest
from policy_fakes import ALICE, clock, make_ctx, make_state

from helpdesk.policy.context import Action, ActionType
from helpdesk.policy.engine import PolicyEngine

DESK_ACTIONS = (
    ActionType.CLAIM_TICKET,
    ActionType.ASSIGN_TICKET,
    ActionType.CHANGE_TICKET_STATUS,
    ActionType.TRIAGE_TICKET,
    ActionType.ADD_TICKET_NOTE,
)


def check(action_type: ActionType, **ctx_values):
    ctx = make_ctx(channel="portal", **ctx_values)
    return PolicyEngine(clock()).check(Action(type=action_type, ticket_id=1), ctx, make_state())


@pytest.mark.parametrize("action_type", DESK_ACTIONS)
@pytest.mark.parametrize("role", ["it_agent", "it_admin"])
def test_it_staff_may_use_the_ticket_desk(action_type, role):
    decision = check(action_type, actor_employee_id=ALICE, role=role)

    assert (decision.outcome, decision.rule_ids) == ("allow", ("SEC-03",))


@pytest.mark.parametrize("action_type", DESK_ACTIONS)
@pytest.mark.parametrize("role", ["employee", "dept_head", "hr", "executive", None])
def test_everyone_else_is_refused(action_type, role):
    decision = check(action_type, actor_employee_id=ALICE, role=role)

    assert (decision.outcome, decision.reason) == ("denied", "staff_only")


def test_a_staff_role_without_a_logged_in_actor_is_refused():
    decision = check(ActionType.CLAIM_TICKET, actor_employee_id=None, role="it_admin")

    assert decision.outcome == "denied"


def test_the_rule_stays_silent_for_other_actions():
    ctx = make_ctx(channel="portal", actor_employee_id=ALICE, role="employee")
    decision = PolicyEngine(clock()).check(Action(type=ActionType.LOGIN), ctx, make_state())

    assert decision.outcome == "allow"
    assert decision.rule_ids == ()
