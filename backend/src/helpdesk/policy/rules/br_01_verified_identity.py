"""BR-01: password reset / unlock needs an OTP-verified identity, at most 15 minutes old."""

from datetime import timedelta

from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind

MAX_VERIFICATION_AGE = timedelta(minutes=15)  # BR-01

_VERIFY_HINT = (
    "Bạn cần xác minh danh tính bằng mã OTP trước khi thực hiện thao tác này. "
    "Vui lòng cung cấp mã nhân viên để nhận mã xác minh."
)


class VerifiedIdentityRule:
    id = "BR-01"
    kind: RuleKind = "guard"
    channels: frozenset[Channel] = frozenset({"agent"})

    def applies_to(self, action: Action) -> bool:
        return action.type in (ActionType.RESET_PASSWORD, ActionType.UNLOCK_ACCOUNT)

    def evaluate(self, inp: RuleInput) -> Decision | None:
        ctx = inp.ctx
        # Being logged in is deliberately not enough: only an OTP sets verified_employee_id.
        if ctx.verified_employee_id is None:
            return block(self.id, "needs_verification", "identity_not_verified", _VERIFY_HINT)
        verified_at = ctx.verified_at
        if verified_at is None or verified_at.tzinfo is None:
            return block(self.id, "needs_verification", "verification_invalid", _VERIFY_HINT)
        age = inp.clock.now() - verified_at
        if age < timedelta(0):
            return block(self.id, "needs_verification", "verification_invalid", _VERIFY_HINT)
        if age > MAX_VERIFICATION_AGE:
            return block(
                self.id,
                "needs_verification",
                "verification_expired",
                "Phiên xác minh của bạn đã quá 15 phút. "
                "Vui lòng xác minh lại bằng mã OTP để tiếp tục.",
            )
        return allow(self.id, "verification_valid")
