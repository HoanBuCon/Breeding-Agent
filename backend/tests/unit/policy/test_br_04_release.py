"""Releasing a ``security_hold`` is open to ``it_admin`` on the portal and nothing else."""

import pytest
from policy_fakes import clock, make_ctx, make_state

from helpdesk.policy.context import Action, ActionType
from helpdesk.policy.engine import PolicyEngine

RELEASE = Action(type=ActionType.RELEASE_SECURITY_HOLD, target_employee_id=10)


def check(**ctx):
    return PolicyEngine(clock()).check(RELEASE, make_ctx(**ctx), make_state())


def test_the_admin_on_the_portal_is_allowed():
    decision = check(channel="portal", actor_employee_id=10, role="it_admin")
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
def test_everyone_else_is_denied_in_every_mode(ctx, policy_mode):
    decision = check(**ctx, policy_mode=policy_mode)
    assert (decision.outcome, decision.rule_ids) == ("denied", ("BR-04",))
