"""PolicyEngine: runs every applicable rule and merges by strictest outcome (ADR-005)."""

from helpdesk.core.clock import Clock
from helpdesk.policy.context import Action, ActionContext
from helpdesk.policy.decision import SEVERITY, Decision, Outcome
from helpdesk.policy.rules.base import Rule, RuleInput
from helpdesk.policy.rules.registry import DEFAULT_RULES
from helpdesk.policy.state import StateView


def _strictest(outcomes: list[Outcome]) -> Outcome:
    for outcome in SEVERITY:  # strictest first
        if outcome in outcomes:
            return outcome
    return "allow"


class PolicyEngine:
    def __init__(self, clock: Clock, rules: tuple[Rule, ...] = DEFAULT_RULES) -> None:
        self._clock = clock
        self._rules = rules

    def check(self, action: Action, ctx: ActionContext, state: StateView) -> Decision:
        inp = RuleInput(action=action, ctx=ctx, state=state, clock=self._clock)
        enforce_guards = ctx.policy_mode == "enforce"

        # Exceptions from rules propagate on purpose: an unevaluated check must not become allow.
        opinions: list[tuple[Rule, Decision]] = []
        for rule in self._rules:
            if ctx.channel not in rule.channels or not rule.applies_to(action):
                continue
            decision = rule.evaluate(inp)
            if decision is not None:
                opinions.append((rule, decision))

        guard_outcomes: list[Outcome] = [d.outcome for r, d in opinions if r.kind == "guard"]
        guard_outcome = _strictest(guard_outcomes)
        shadow_violations = (
            tuple(r.id for r, d in opinions if r.kind == "guard" and d.outcome != "allow")
            if ctx.policy_mode == "shadow"
            else ()
        )

        # Guards outside enforce mode are measured above but must not shape the result at all.
        counted = [(r, d) for r, d in opinions if r.kind != "guard" or enforce_guards]
        if not counted:
            return Decision(
                outcome="allow",
                guard_outcome=guard_outcome,
                shadow_violations=shadow_violations,
            )
        strictest = _strictest([d.outcome for _, d in counted])
        deciding = [(r, d) for r, d in counted if d.outcome == strictest]
        lead = deciding[0][1]
        return Decision(
            outcome=strictest,
            rule_ids=tuple(r.id for r, _ in deciding),
            reason=lead.reason,
            user_hint=lead.user_hint,
            approver_id=lead.approver_id if strictest == "needs_approval" else None,
            guard_outcome=guard_outcome,
            shadow_violations=shadow_violations,
        )
