"""BR-17: only an ``it_admin`` on the portal, never for themselves, for somebody still here.
FR-ACCESS-05: only the system takes expired access away."""

import pytest
from policy_fakes import ALICE, IT_HEAD, clock, make_ctx, make_state

from helpdesk.policy.context import Action, ActionType
from helpdesk.policy.engine import PolicyEngine


def decide(target: int, **ctx):
    values = {"channel": "portal", "actor_employee_id": IT_HEAD, "role": "it_admin", **ctx}
    action = Action(type=ActionType.CHANGE_OTP_DEVICE, target_employee_id=target)
    return PolicyEngine(clock()).check(action, make_ctx(**values), make_state())


def test_an_it_admin_replaces_the_device_of_somebody_else():
    assert decide(ALICE).outcome == "allow"


@pytest.mark.parametrize(
    "target, ctx",
    [
        (ALICE, {"role": "it_agent"}),
        (ALICE, {"channel": "agent"}),
        (IT_HEAD, {}),
        (999, {}),
    ],
    ids=["not-admin", "through-the-agent", "own-device", "nobody-active"],
)
def test_everything_else_is_denied(target, ctx):
    decision = decide(target, **ctx)

    assert (decision.outcome, decision.rule_ids) == ("denied", ("BR-17",))


@pytest.mark.parametrize("channel, outcome", [("system", "allow"), ("portal", "denied")])
def test_only_the_system_expires_access(channel, outcome):
    action = Action(type=ActionType.EXPIRE_ACCESS)

    decision = PolicyEngine(clock()).check(action, make_ctx(channel=channel), make_state())

    assert decision.outcome == outcome
