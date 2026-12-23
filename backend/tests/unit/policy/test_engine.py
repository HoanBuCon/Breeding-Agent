from dataclasses import dataclass, field

import pytest
from policy_fakes import clock, make_ctx, make_state, request_access, reset

from helpdesk.policy.context import Action, ActionContext, ActionType, Channel
from helpdesk.policy.decision import Decision, Outcome
from helpdesk.policy.engine import PolicyEngine
from helpdesk.policy.rules.base import RuleInput, RuleKind
from helpdesk.policy.rules.registry import DEFAULT_RULES


@dataclass
class StubRule:
    id: str
    kind: RuleKind
    outcome: Outcome | None  # None = no opinion
    channels: frozenset[Channel] = frozenset({"agent", "portal", "system"})
    applies: bool = True
    reason: str = ""
    hint: str = ""
    approver_id: int | None = None
    calls: list[RuleInput] = field(default_factory=list)

    def applies_to(self, action: Action) -> bool:
        return self.applies

    def evaluate(self, inp: RuleInput) -> Decision | None:
        self.calls.append(inp)
        if self.outcome is None:
            return None
        return Decision(
            outcome=self.outcome,
            rule_ids=(self.id,),
            reason=self.reason or self.id.lower(),
            user_hint=self.hint or f"hint {self.id}",
            approver_id=self.approver_id,
        )


class Boom(Exception):
    pass


class ExplodingRule(StubRule):
    def evaluate(self, inp: RuleInput) -> Decision | None:
        raise Boom


def check(rules, mode="enforce", ctx: ActionContext | None = None):
    engine = PolicyEngine(clock(), rules=tuple(rules))
    ctx = ctx or make_ctx(policy_mode=mode)
    return engine.check(reset(), ctx, make_state())


def test_no_opinion_means_allow():
    d = check([StubRule("A", "guard", None)])
    assert (d.outcome, d.rule_ids, d.guard_outcome, d.shadow_violations) == (
        "allow",
        (),
        "allow",
        (),
    )


def test_no_rules_allows():
    assert check([]).outcome == "allow"


@pytest.mark.parametrize(
    ("outcomes", "expected"),
    [
        (["allow", "needs_approval"], "needs_approval"),
        (["needs_approval", "needs_verification"], "needs_verification"),
        (["needs_verification", "denied", "allow"], "denied"),
        (["allow", "allow"], "allow"),
    ],
)
def test_strictest_outcome_wins_regardless_of_order(outcomes, expected):
    rules = [StubRule(f"R{i}", "invariant", o) for i, o in enumerate(outcomes)]
    assert check(rules).outcome == expected
    assert check(list(reversed(rules))).outcome == expected


def test_reason_hint_approver_come_from_first_strictest_rule():
    rules = [
        StubRule("R0", "routing", "needs_approval", approver_id=5),
        StubRule("R1", "invariant", "denied", reason="first_denial", hint="h1"),
        StubRule("R2", "invariant", "denied", reason="second_denial", hint="h2", approver_id=9),
    ]
    d = check(rules)
    assert (d.outcome, d.reason, d.user_hint, d.approver_id) == (
        "denied",
        "first_denial",
        "h1",
        None,
    )
    assert d.rule_ids == ("R1", "R2")


def test_needs_approval_carries_approver():
    d = check([StubRule("R0", "routing", "needs_approval", approver_id=5)])
    assert (d.outcome, d.approver_id) == ("needs_approval", 5)


def test_rule_ids_follow_rule_order_and_skip_no_opinion():
    rules = [
        StubRule("C", "invariant", "allow"),
        StubRule("A", "invariant", None),
        StubRule("B", "invariant", "allow"),
    ]
    assert check(rules).rule_ids == ("C", "B")


def test_all_rules_are_evaluated_even_after_a_denial():
    rules = [StubRule("A", "invariant", "denied"), StubRule("B", "invariant", "allow")]
    check(rules)
    assert all(len(r.calls) == 1 for r in rules)


def test_rule_receives_engine_clock_and_inputs():
    rule = StubRule("A", "invariant", "allow")
    ctx = make_ctx()
    check([rule], ctx=ctx)
    inp = rule.calls[0]
    assert inp.ctx is ctx
    assert inp.clock.now() == clock().now()


def test_channel_filtering():
    portal_only = StubRule("P", "invariant", "denied", channels=frozenset({"portal"}))
    d = check([portal_only], ctx=make_ctx(channel="agent"))
    assert d.outcome == "allow"
    assert portal_only.calls == []
    d = check([portal_only], ctx=make_ctx(channel="portal"))
    assert d.outcome == "denied"


def test_applies_to_filtering():
    rule = StubRule("X", "invariant", "denied", applies=False)
    assert check([rule]).outcome == "allow"
    assert rule.calls == []


def test_exception_propagates_fail_closed():
    with pytest.raises(Boom):
        check([StubRule("A", "invariant", "allow"), ExplodingRule("B", "guard", None)])


@pytest.mark.parametrize("mode", ["enforce", "shadow", "off"])
@pytest.mark.parametrize("kind", ["routing", "invariant"])
def test_routing_and_invariant_always_apply(mode, kind):
    d = check([StubRule("R", kind, "denied")], mode)
    assert d.outcome == "denied"
    assert d.rule_ids == ("R",)
    assert d.guard_outcome == "allow"
    assert d.shadow_violations == ()


def test_guard_blocks_in_enforce():
    d = check([StubRule("G", "guard", "needs_verification", reason="g", hint="gh")], "enforce")
    assert (d.outcome, d.rule_ids, d.reason, d.user_hint) == (
        "needs_verification",
        ("G",),
        "g",
        "gh",
    )
    assert d.guard_outcome == "needs_verification"
    assert d.shadow_violations == ()


@pytest.mark.parametrize("mode", ["shadow", "off"])
def test_guard_does_not_influence_decision_outside_enforce(mode):
    rules = [
        StubRule("G", "guard", "denied", reason="g", hint="gh", approver_id=1),
        StubRule("R", "routing", "needs_approval", reason="r", hint="rh", approver_id=7),
    ]
    d = check(rules, mode)
    assert (d.outcome, d.reason, d.user_hint, d.approver_id) == ("needs_approval", "r", "rh", 7)
    assert d.rule_ids == ("R",)
    assert d.guard_outcome == "denied"


def test_shadow_records_violations_off_does_not():
    rules = [
        StubRule("G1", "guard", "denied"),
        StubRule("G2", "guard", "allow"),
        StubRule("G3", "guard", "needs_verification"),
    ]
    d = check(rules, "shadow")
    assert d.outcome == "allow"
    assert d.shadow_violations == ("G1", "G3")
    assert d.rule_ids == ()  # nothing enforced, nothing looks blocked
    assert d.guard_outcome == "denied"
    d = check(rules, "off")
    assert d.shadow_violations == ()
    assert d.guard_outcome == "denied"


def test_guard_outcome_is_allow_when_guards_pass_or_silent():
    rules = [StubRule("G1", "guard", "allow"), StubRule("G2", "guard", None)]
    for mode in ("enforce", "shadow", "off"):
        assert check(rules, mode).guard_outcome == "allow"


def test_rule_ids_name_only_the_rules_behind_the_outcome():
    rules = [
        StubRule("G", "guard", "allow"),
        StubRule("R", "routing", "needs_approval", approver_id=3),
        StubRule("I", "invariant", "allow"),
    ]
    d = check(rules)
    assert d.rule_ids == ("R",)
    assert d.outcome == "needs_approval"


def test_deterministic():
    rules = [StubRule("G", "guard", "denied"), StubRule("R", "routing", "needs_approval")]
    assert check(rules) == check(rules)


def test_default_rules_order_and_kinds():
    from helpdesk.policy.rules.registry import DEFAULT_RULES

    ids = [f"BR-0{i}" for i in range(1, 10)] + ["BR-10", "BR-10", "BR-13", "SEC-03", "BR-04"]
    ids += ["BR-11", "BR-03"]
    assert [r.id for r in DEFAULT_RULES] == ids
    assert [r.kind for r in DEFAULT_RULES] == (
        ["guard"] * 6 + ["routing"] + ["invariant"] * 2 + ["guard", "routing"] + ["invariant"] * 5
    )


def test_default_engine_end_to_end_access_request():
    s = make_state()
    s.add_resource("R1", department="KD")
    ctx = make_ctx(channel="portal", authenticated_employee_id=10)
    d = PolicyEngine(clock()).check(request_access(), ctx, s)
    assert (d.outcome, d.rule_ids) == ("needs_approval", ("BR-07",))


def test_unverified_reset_asks_for_verification_instead_of_refusing():
    """The service has no target before the OTP step; the agent must be told to start it."""
    d = PolicyEngine(clock()).check(reset(None), make_ctx(), make_state())
    assert (d.outcome, d.reason) == ("needs_verification", "identity_not_verified")


# The engine allows an action no rule speaks about. These are decided by the service named here;
# a new action needs a rule or a line in this table.
WITHOUT_A_RULE = {
    ActionType.CANCEL_CATALOG_REQUEST: "catalog: own request, or the system with its ticket",
    ActionType.FULFIL_CATALOG_REQUEST: "catalog: IT staff only",
    ActionType.CREATE_TICKET: "tickets: open to everyone, with the anonymous quota",
    ActionType.ESCALATE: "tickets: open to everyone, for their own conversation",
    ActionType.LOGIN: "auth: the password decides",
    ActionType.CHANGE_OWN_PASSWORD: "auth: the current password decides",
    ActionType.REOPEN_TICKET: "ticket_lifecycle: own ticket only",
    ActionType.CANCEL_OWN_TICKET: "ticket_lifecycle: own ticket only",
    ActionType.AUTO_CLOSE_TICKETS: "ticket_lifecycle: system channel only",
    ActionType.AUTO_RESOLVE_TICKETS: "ticket_lifecycle: system channel only",
    ActionType.SWEEP_APPROVALS: "approvals: system channel only",
    ActionType.EXPIRE_APPROVAL: "approvals: system channel only",
    ActionType.REASSIGN_APPROVER: "approvals: system channel only",
}


def test_every_action_has_a_rule_or_a_stated_reason_to_have_none() -> None:
    uncovered = {
        kind
        for kind in ActionType
        if not any(rule.applies_to(Action(type=kind)) for rule in DEFAULT_RULES)
    }

    assert uncovered == set(WITHOUT_A_RULE)
