"""BR-03 for access rights (SV-05): people only give up their own, after logging in.

An invariant on every channel, because with no rule to speak for it the engine would allow it.
"""

from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind


class OwnAccessOnlyRule:
    id = "BR-03"
    kind: RuleKind = "invariant"
    channels: frozenset[Channel] = frozenset({"agent", "portal", "system"})

    def applies_to(self, action: Action) -> bool:
        return action.type is ActionType.REVOKE_ACCESS

    def evaluate(self, inp: RuleInput) -> Decision | None:
        requester = inp.ctx.authenticated_employee_id
        if requester is None or inp.action.target_employee_id != requester:
            return block(
                self.id,
                "denied",
                "access_revoke_self_only",
                "Bạn cần đăng nhập và chỉ gỡ được quyền của chính mình.",
            )
        return allow(self.id, "own_access")
