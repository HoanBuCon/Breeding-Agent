"""BR-04, the other half: opening someone else's locked account is for ``it_admin`` on the portal,
whether it is a ``security_hold`` or a lock after wrong passwords (FR-AUTH-02).

An invariant on every channel: with no rule to speak for it the engine would allow the action,
so the agent and system channels are refused here, also when the guards are switched off.
"""

from helpdesk.contract.enums import EmployeeRole
from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind


class AdminUnlockRule:
    id = "BR-04"
    kind: RuleKind = "invariant"
    channels: frozenset[Channel] = frozenset({"agent", "portal", "system"})

    def applies_to(self, action: Action) -> bool:
        return action.type in (ActionType.RELEASE_SECURITY_HOLD, ActionType.RELEASE_LOGIN_LOCK)

    def evaluate(self, inp: RuleInput) -> Decision | None:
        ctx = inp.ctx
        if (
            ctx.channel != "portal"
            or ctx.actor_employee_id is None
            or ctx.role != EmployeeRole.IT_ADMIN.value
        ):
            return block(
                self.id,
                "denied",
                "unlock_admin_only",
                "Chỉ quản trị IT mới mở khóa được tài khoản của người khác.",
            )
        return allow(self.id, "admin_release")
