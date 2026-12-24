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


def test_it_staff_may_use_the_ticket_desk():
    for action_type in DESK_ACTIONS:
        for role in ("it_agent", "it_admin"):
            decision = check(action_type, actor_employee_id=ALICE, role=role)
            assert (decision.outcome, decision.rule_ids) == ("allow", ("SEC-03",))


def test_everyone_else_is_refused():
    for action_type in DESK_ACTIONS:
        for role in ("employee", "dept_head", "hr", "executive", None):
            decision = check(action_type, actor_employee_id=ALICE, role=role)
            assert (decision.outcome, decision.reason) == ("denied", "staff_only"), role
        assert check(action_type, actor_employee_id=None, role="it_admin").outcome == "denied"
