"""BR-17: replacing the device that receives codes is never done through the agent. An
``it_admin`` does it on the portal, for somebody else who still works here (URD 3.6).

An invariant on every channel: with no rule to speak for it the engine would allow the action.
"""

from helpdesk.contract.enums import EmployeeRole
from helpdesk.models.enums import EmploymentStatus
from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind


class DeviceChangeRule:
    id = "BR-17"
    kind: RuleKind = "invariant"
    channels: frozenset[Channel] = frozenset({"agent", "portal", "system"})

    def applies_to(self, action: Action) -> bool:
        return action.type is ActionType.CHANGE_OTP_DEVICE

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
                "device_change_admin_only",
                "Chỉ quản trị IT mới đổi được thiết bị nhận mã xác minh.",
            )
        target_id = inp.action.target_employee_id
        if target_id is None:
            return allow(self.id, "unknown_target")  # the service says what is missing
        if target_id == ctx.actor_employee_id:
            return block(
                self.id,
                "denied",
                "device_change_own",
                "Bạn không thể tự đổi thiết bị của mình. Hãy nhờ quản trị IT khác.",
            )
        target = inp.state.employee(target_id)
        if target is None or target.employment_status != EmploymentStatus.ACTIVE.value:
            return block(
                self.id,
                "denied",
                "device_change_target_inactive",
                "Chỉ đổi thiết bị cho nhân viên đang làm việc.",
            )
        return allow(self.id, "admin_device_change")
