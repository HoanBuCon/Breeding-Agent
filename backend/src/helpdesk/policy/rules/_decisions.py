"""Small constructors so every rule builds its Decision the same way."""

from helpdesk.policy.decision import Decision, Outcome


def allow(rule_id: str, reason: str = "ok") -> Decision:
    return Decision(outcome="allow", rule_ids=(rule_id,), reason=reason)


def block(rule_id: str, outcome: Outcome, reason: str, user_hint: str) -> Decision:
    return Decision(outcome=outcome, rule_ids=(rule_id,), reason=reason, user_hint=user_hint)
