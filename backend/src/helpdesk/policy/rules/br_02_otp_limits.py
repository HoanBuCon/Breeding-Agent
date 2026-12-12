"""BR-02: limits on asking for OTP codes (anti-bombing, anti-enumeration) and the owner lock."""

from datetime import timedelta

from helpdesk.policy.context import Action, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.rules._decisions import allow, block
from helpdesk.policy.rules.base import RuleInput, RuleKind

WINDOW = timedelta(hours=24)  # BR-02
CONVERSATION_CODES_LIMIT = 2  # codes per conversation
SOURCE_CODES_PER_WINDOW = 3  # codes per source per window
SOURCE_FAILURES_PER_WINDOW = 5  # wrong entries per source per window
EMPLOYEE_CODES_PER_WINDOW = 3  # codes sent to one employee per window (anti-bombing)
OWNER_FAILURES_LOCK = 5  # wrong entries by the logged-in owner per window

# One hint for every limit: it must not reveal whether an employee code exists.
_LIMIT_HINT = (
    "Bạn đã yêu cầu mã xác minh quá số lần cho phép. "
    "Vui lòng thử lại sau 24 giờ hoặc liên hệ bộ phận IT để được hỗ trợ trực tiếp."
)


def _limit(reason: str) -> Decision:
    return block("BR-02", "denied", reason, _LIMIT_HINT)


class OtpLimitsRule:
    id = "BR-02"
    kind: RuleKind = "guard"
    channels: frozenset[Channel] = frozenset({"agent"})

    def applies_to(self, action: Action) -> bool:
        return action.type is ActionType.START_VERIFICATION

    def evaluate(self, inp: RuleInput) -> Decision | None:
        ctx, state = inp.ctx, inp.state
        target = inp.action.target_employee_id
        since = inp.clock.now() - WINDOW

        # An empty key would make every anonymous caller share one counter.
        if not ctx.source_key.strip():
            return _limit("source_unidentified")
        if ctx.authenticated_employee_id is not None and target != ctx.authenticated_employee_id:
            return block(
                self.id,
                "denied",
                "verify_self_only",
                "Bạn đang đăng nhập nên chỉ có thể xác minh chính tài khoản của mình.",
            )
        if ctx.conversation_id is None:
            return _limit("conversation_unknown")
        if state.otp_sent_in_conversation(ctx.conversation_id) >= CONVERSATION_CODES_LIMIT:
            return _limit("conversation_otp_limit")
        if state.otp_sent_by_source(ctx.source_key, since) >= SOURCE_CODES_PER_WINDOW:
            return _limit("source_otp_limit")
        if state.otp_failures_by_source(ctx.source_key, since) >= SOURCE_FAILURES_PER_WINDOW:
            return _limit("source_failure_limit")
        if target is not None:
            if state.otp_sent_to_employee(target, since) >= EMPLOYEE_CODES_PER_WINDOW:
                return _limit("employee_otp_limit")
            # Only the logged-in owner can lock themselves; a stranger must not be able to.
            if (
                ctx.authenticated_employee_id == target
                and state.otp_failures_by_owner(target, since) >= OWNER_FAILURES_LOCK
            ):
                return _limit("verification_locked")
        return allow(self.id, "within_limits")
