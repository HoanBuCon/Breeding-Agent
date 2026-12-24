"""FR-ACCESS-05: taking away access whose time ran out is done by the system itself.

An invariant on every channel: with no rule to speak for it the engine would allow the action.
"""

from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind


class AccessExpiryRule:
    id = "FR-ACCESS-05"
    kind: RuleKind = "invariant"
    channels: frozenset[Channel] = frozenset({"agent", "portal", "system"})

    def applies_to(self, action: Action) -> bool:
        return action.type is ActionType.EXPIRE_ACCESS

    def evaluate(self, inp: RuleInput) -> Decision | None:
        if inp.ctx.channel != "system":
            return block(self.id, "denied", "system_only", "Chỉ hệ thống mới làm được việc này.")
        return allow(self.id, "system")
