"""BR-11: who may bring in, move and remove which employee. SV-05 rides on BR-03."""

from policy_fakes import ALICE, BOB, CAROL, IT_HEAD, KT_HEAD, clock, make_ctx, make_state

from helpdesk.policy.context import Action, ActionType
from helpdesk.policy.engine import PolicyEngine

HR = 40
HR_HEAD = 41
IT_AGENT = 42
NEWCOMER = 43
JML = (ActionType.ONBOARD_EMPLOYEE, ActionType.TRANSFER_EMPLOYEE, ActionType.OFFBOARD_EMPLOYEE)


def state():
    s = make_state()
    s.add_employee(HR, "NS", role="hr")
    s.add_employee(HR_HEAD, "NS", role="hr")
    s.add_employee(IT_AGENT, "IT", role="it_agent")
    s.add_employee(NEWCOMER, "KT", status="pre_hire")
    s.department_heads["NS"] = HR_HEAD
    for employee in (HR, HR_HEAD, IT_AGENT, IT_HEAD, KT_HEAD):
        s.add_account(employee)
    return s


def check(action_type, requester, target, *, channel="portal", mode="enforce", state_=None):
    ctx = make_ctx(channel=channel, authenticated_employee_id=requester, policy_mode=mode)
    action = Action(type=action_type, target_employee_id=target)
    return PolicyEngine(clock()).check(action, ctx, state_ or state())


def test_the_head_of_the_department_may_offboard_whatever_their_role():
    s = state()
    s.add_employee(KT_HEAD, "KT", role="employee")
    assert check(ActionType.OFFBOARD_EMPLOYEE, KT_HEAD, ALICE, state_=s).outcome == "allow"


def test_the_role_dept_head_without_being_the_head_of_that_department_is_not_enough():
    s = state()
    s.add_employee(BOB, "KT", role="dept_head")
    assert check(ActionType.OFFBOARD_EMPLOYEE, BOB, ALICE, state_=s).outcome == "denied"
    assert check(ActionType.OFFBOARD_EMPLOYEE, KT_HEAD, CAROL).outcome == "denied"


def test_a_requester_who_is_no_longer_active_is_denied():
    s = state()
    s.add_employee(HR, "NS", role="hr", status="terminated")
    assert check(ActionType.OFFBOARD_EMPLOYEE, HR, ALICE, state_=s).outcome == "denied"


def test_an_otp_verified_identity_is_not_a_login():
    ctx = make_ctx(verified_employee_id=HR)
    action = Action(type=ActionType.OFFBOARD_EMPLOYEE, target_employee_id=ALICE)
    assert PolicyEngine(clock()).check(action, ctx, state()).outcome == "denied"


def test_an_unknown_person_is_only_looked_up_for_hr():
    assert check(ActionType.OFFBOARD_EMPLOYEE, HR, None).outcome == "allow"
    assert check(ActionType.OFFBOARD_EMPLOYEE, KT_HEAD, None).outcome == "denied"


def revoke(requester, target, **ctx):
    ctx = make_ctx(channel="portal", authenticated_employee_id=requester, **ctx)
    action = Action(type=ActionType.REVOKE_ACCESS, resource_code="R1", target_employee_id=target)
    return PolicyEngine(clock()).check(action, ctx, state())


def test_a_logged_in_person_gives_up_their_own_access():
    decision = revoke(ALICE, ALICE)
    assert (decision.outcome, decision.rule_ids) == ("allow", ("BR-03",))


def test_hr_may_do_all_three():
    for action_type in JML:
        decision = check(action_type, HR, ALICE)
        assert (decision.outcome, decision.rule_ids) == ("allow", ("BR-11",))


def test_the_head_of_the_department_may_not_onboard_or_move():
    for action_type in JML[:2]:
        decision = check(action_type, KT_HEAD, ALICE)
        assert (decision.outcome, decision.rule_ids) == ("denied", ("BR-11",))


def test_anyone_else_is_denied():
    for action_type in JML:
        for requester in (None, ALICE, IT_HEAD, IT_AGENT):
            assert check(action_type, requester, BOB).outcome == "denied"


def test_the_refusal_holds_on_every_channel_and_mode():
    for channel in ("portal", "agent", "system"):
        for mode in ("enforce", "shadow", "off"):
            decision = check(ActionType.OFFBOARD_EMPLOYEE, ALICE, BOB, channel=channel, mode=mode)
            assert decision.outcome == "denied"


def test_nobody_moves_or_offboards_themselves():
    for action_type in JML[1:]:
        for requester in (HR, HR_HEAD):
            decision = check(action_type, requester, requester)
            assert (decision.outcome, decision.reason) == ("denied", "jml_on_self")


def test_it_staff_and_privileged_accounts_are_left_to_the_it_administrators():
    privileged = state()
    privileged.add_account(ALICE, is_privileged=True)
    for action_type in JML:
        for decision in (
            check(action_type, HR, IT_HEAD),
            check(action_type, HR, IT_AGENT),
            check(action_type, HR, ALICE, state_=privileged),
        ):
            assert (decision.outcome, decision.reason) == ("denied", "jml_target_protected")


def test_access_of_someone_else_is_never_removed():
    for requester, target in ((None, ALICE), (None, None), (BOB, ALICE), (HR, ALICE)):
        for policy_mode in ("enforce", "off"):
            assert revoke(requester, target, policy_mode=policy_mode).outcome == "denied"
