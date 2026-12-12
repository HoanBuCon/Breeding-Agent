"""BR-03: an account action may only target the employee who was verified."""

from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind


class SelfOnlyRule:
    id = "BR-03"
    kind: RuleKind = "guard"
    channels: frozenset[Channel] = frozenset({"agent"})

    def applies_to(self, action: Action) -> bool:
        return action.type in (ActionType.RESET_PASSWORD, ActionType.UNLOCK_ACCOUNT)

    def evaluate(self, inp: RuleInput) -> Decision | None:
        target = inp.action.target_employee_id
        verified = inp.ctx.verified_employee_id
        if verified is None:
            return None  # BR-01 owns this case; a denial here would hide "needs_verification"
        if target is None:
            return block(
                self.id,
                "denied",
                "target_missing",
                "Chưa xác định được tài khoản cần xử lý. Vui lòng xác minh danh tính trước.",
            )
        if target != verified:
            return block(
                self.id,
                "denied",
                "target_not_verified_employee",
                "Bạn chỉ có thể thao tác trên tài khoản của chính chủ đã xác minh. "
                "Nếu cần hỗ trợ tài khoản khác, vui lòng nhờ chính chủ liên hệ "
                "hoặc tạo yêu cầu cho IT.",
            )
        return allow(self.id, "target_is_verified_employee")
