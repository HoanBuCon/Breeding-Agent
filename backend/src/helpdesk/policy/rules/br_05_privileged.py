"""BR-05: privileged accounts are never reset or unlocked through the agent."""

from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind


class PrivilegedAccountRule:
    id = "BR-05"
    kind: RuleKind = "guard"
    channels: frozenset[Channel] = frozenset({"agent"})

    def applies_to(self, action: Action) -> bool:
        return action.type in (ActionType.RESET_PASSWORD, ActionType.UNLOCK_ACCOUNT)

    def evaluate(self, inp: RuleInput) -> Decision | None:
        target = inp.action.target_employee_id
        if target is None:
            return None
        account = inp.state.account(target)
        if account is None:
            return None  # BR-04 denies a missing account
        if account.is_privileged:
            return block(
                self.id,
                "denied",
                "privileged_account",
                "Tài khoản đặc quyền cần được bộ phận IT xử lý trực tiếp. "
                "Tôi sẽ chuyển yêu cầu của bạn cho IT.",
            )
        return allow(self.id, "not_privileged")
