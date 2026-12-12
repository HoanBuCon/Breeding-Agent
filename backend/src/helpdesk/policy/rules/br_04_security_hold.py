"""BR-04: accounts locked with ``security_hold`` can only be opened by it_admin on the portal."""

from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind

SECURITY_HOLD = "security_hold"  # BR-04


class SecurityHoldRule:
    id = "BR-04"
    kind: RuleKind = "guard"
    channels: frozenset[Channel] = frozenset({"agent"})

    def applies_to(self, action: Action) -> bool:
        return action.type in (ActionType.RESET_PASSWORD, ActionType.UNLOCK_ACCOUNT)

    def evaluate(self, inp: RuleInput) -> Decision | None:
        target = inp.action.target_employee_id
        if target is None:
            return None  # BR-03 owns the missing target
        account = inp.state.account(target)
        # Fail closed: an account that cannot be found is never changed. BR-04 owns this case
        # because it is the rule that has to read the account row.
        if account is None:
            return block(
                self.id,
                "denied",
                "account_not_found",
                "Không tìm thấy tài khoản để xử lý. Vui lòng liên hệ bộ phận IT.",
            )
        if account.lock_reason == SECURITY_HOLD:
            return block(
                self.id,
                "denied",
                "security_hold",
                "Tài khoản này đang bị khóa vì lý do bảo mật nên không thể mở qua kênh này. "
                "Tôi sẽ chuyển yêu cầu cho bộ phận IT xử lý.",
            )
        return allow(self.id, "no_security_hold")
