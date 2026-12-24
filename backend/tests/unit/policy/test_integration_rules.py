"""FR-INT-05, 08, 11, 14: the rules of the external ticket system."""

from policy_fakes import ALICE, BOB, clock, make_ctx, make_state

from helpdesk.policy.context import DESK_ACTIONS, Action, ActionType
from helpdesk.policy.engine import PolicyEngine


def check(
    action_type: ActionType, *, channel: str = "portal", desk: str = "core", **ctx_values: object
):
    state = make_state()
    state.desk = desk
    state.ticket_requesters = {1: ALICE}
    ctx = make_ctx(channel=channel, **ctx_values)
    return PolicyEngine(clock()).check(Action(type=action_type, ticket_id=1), ctx, state)


def test_work_on_the_desk_is_refused_only_while_the_desk_is_elsewhere():
    for action_type in (*DESK_ACTIONS, ActionType.FULFIL_CATALOG_REQUEST):
        refused = check(action_type, desk="glpi", actor_employee_id=BOB, role="it_admin")

        assert (refused.outcome, refused.reason) == ("denied", "desk_is_external")
        assert check(action_type, actor_employee_id=BOB, role="it_admin").outcome == "allow"


def test_only_the_requester_replies_and_only_on_the_portal():
    assert check(ActionType.REPLY_TO_TICKET, actor_employee_id=ALICE).outcome == "allow"
    for actor in (BOB, None):
        assert check(ActionType.REPLY_TO_TICKET, actor_employee_id=actor).outcome == "denied"
    for channel in ("agent", "system"):
        decision = check(ActionType.REPLY_TO_TICKET, channel=channel, actor_employee_id=ALICE)
        assert decision.outcome == "denied"


def test_only_the_system_applies_external_changes_and_switches():
    system_only = (
        ActionType.APPLY_EXTERNAL_CHANGE,
        ActionType.SWITCH_DESK,
        ActionType.SWITCH_IDENTITY,
        ActionType.UNLINK_IDENTITY,
    )
    for action_type in system_only:
        assert check(action_type, channel="system").outcome == "allow"
        for channel in ("portal", "agent"):
            decision = check(action_type, channel=channel, actor_employee_id=ALICE, role="it_admin")
            assert decision.outcome == "denied"
