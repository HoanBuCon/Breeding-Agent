"""FR-INT-05, 14 and FR-IDP-08, 13: applying what an external system says, switching where tickets
or accounts are kept and dropping the tie to an external account are done by the system itself (the
worker and the command line), never on behalf of a person or the agent."""

from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind

_SYSTEM_ACTIONS = (
    ActionType.APPLY_EXTERNAL_CHANGE,
    ActionType.SWITCH_DESK,
    ActionType.SWITCH_IDENTITY,
    ActionType.UNLINK_IDENTITY,
)


class SystemIntegrationRule:
    id = "INT-05"
    kind: RuleKind = "invariant"
    channels: frozenset[Channel] = frozenset({"agent", "portal", "system"})

    def applies_to(self, action: Action) -> bool:
        return action.type in _SYSTEM_ACTIONS

    def evaluate(self, inp: RuleInput) -> Decision | None:
        if inp.ctx.channel != "system":
            return block(self.id, "denied", "system_only", "Chỉ hệ thống mới làm được việc này.")
        return allow(self.id, "system")
