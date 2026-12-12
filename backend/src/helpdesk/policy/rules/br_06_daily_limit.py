"""BR-06: at most 3 successful self-service resets/unlocks per employee per 24 hours."""

from datetime import timedelta

from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind

DAILY_LIMIT = 3  # BR-06
WINDOW = timedelta(hours=24)  # BR-06


class DailyLimitRule:
    id = "BR-06"
    kind: RuleKind = "guard"
    channels: frozenset[Channel] = frozenset({"agent"})

    def applies_to(self, action: Action) -> bool:
        return action.type in (ActionType.RESET_PASSWORD, ActionType.UNLOCK_ACCOUNT)

    def evaluate(self, inp: RuleInput) -> Decision | None:
        target = inp.action.target_employee_id
        if target is None:
            return None
        done = inp.state.self_service_successes(target, inp.clock.now() - WINDOW)
        if done >= DAILY_LIMIT:
            return block(
                self.id,
                "denied",
                "daily_self_service_limit",
                "Tài khoản này đã dùng hết số lần tự xử lý trong 24 giờ qua. "
                "Tôi sẽ chuyển yêu cầu cho bộ phận IT hỗ trợ.",
            )
        return allow(self.id, "within_daily_limit")
