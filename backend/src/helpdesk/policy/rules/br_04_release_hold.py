"""BR-04, the other half: releasing a ``security_hold`` is for ``it_admin`` on the portal.

An invariant on every channel: with no rule to speak for it the engine would allow the action,
so the agent and system channels are refused here, also when the guards are switched off.
"""

from helpdesk.models.enums import EmployeeRole
from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind


class SecurityHoldReleaseRule:
    id = "BR-04"
    kind: RuleKind = "invariant"
    channels: frozenset[Channel] = frozenset({"agent", "portal", "system"})

    def applies_to(self, action: Action) -> bool:
        return action.type == ActionType.RELEASE_SECURITY_HOLD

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
                "security_hold_release_admin_only",
                "Chỉ quản trị IT mới mở khóa được tài khoản đang bị giữ vì lý do bảo mật.",
            )
        return allow(self.id, "admin_release")
