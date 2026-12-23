"""Opening a locked account is open to ``it_admin`` on the portal and nothing else."""

import pytest
from policy_fakes import clock, make_ctx, make_state

from helpdesk.policy.context import Action, ActionType
from helpdesk.policy.engine import PolicyEngine

RELEASES = [ActionType.RELEASE_SECURITY_HOLD, ActionType.RELEASE_LOGIN_LOCK]


def check(action_type, **ctx):
    action = Action(type=action_type, target_employee_id=10)
    return PolicyEngine(clock()).check(action, make_ctx(**ctx), make_state())


@pytest.mark.parametrize("action_type", RELEASES)
def test_the_admin_on_the_portal_is_allowed(action_type):
    decision = check(action_type, channel="portal", actor_employee_id=10, role="it_admin")
    assert (decision.outcome, decision.rule_ids) == ("allow", ("BR-04",))


@pytest.mark.parametrize(
    "ctx",
    [
        {"channel": "agent", "actor_employee_id": 10, "role": "it_admin"},
        {"channel": "system", "role": "it_admin"},
        {"channel": "portal", "actor_employee_id": 10, "role": "it_agent"},
        {"channel": "portal", "actor_employee_id": 10, "role": "employee"},
        {"channel": "portal", "actor_employee_id": None, "role": "it_admin"},
    ],
)
@pytest.mark.parametrize("policy_mode", ["enforce", "shadow", "off"])
@pytest.mark.parametrize("action_type", RELEASES)
def test_everyone_else_is_denied_in_every_mode(ctx, policy_mode, action_type):
    decision = check(action_type, **ctx, policy_mode=policy_mode)
    assert (decision.outcome, decision.rule_ids) == ("denied", ("BR-04",))
