"""Account tools (SV-01, SV-02). The target is always the VERIFIED employee of the conversation."""

from pydantic import BaseModel, ConfigDict

from helpdesk.agent.tools.registry import ToolEnv, ToolOutcome, ToolSpec
from helpdesk.policy.context import ActionContext
from helpdesk.policy.decision import Decision
from helpdesk.services import accounts
from helpdesk.services.state_view import SqlStateView


class NoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _unlock_account(env: ToolEnv, _args: NoArgs) -> ToolOutcome:
    result = accounts.unlock_account(env.session, env.ctx, policy=env.policy, clock=env.clock)
    return ToolOutcome(
        status="ok" if result.ok else result.decision.outcome,
        data=result.data,
        decision=result.decision,
    )


def _unlock_natural_key(ctx: ActionContext, _args: NoArgs) -> str | None:
    if ctx.conversation_id is None or ctx.verified_employee_id is None:
        return None
    return f"unlock_account:{ctx.conversation_id}:{ctx.verified_employee_id}"


def _get_my_account_status(env: ToolEnv, _args: NoArgs) -> ToolOutcome:
    verified = env.ctx.verified_employee_id
    if verified is None:
        # Logged in but not OTP-verified: account data needs the step-up like the actions do.
        return ToolOutcome(
            status="needs_verification",
            decision=Decision(
                outcome="needs_verification",
                reason="identity_not_verified",
                user_hint=(
                    "Bạn cần xác minh danh tính bằng mã OTP trước khi xem trạng thái tài khoản."
                ),
            ),
        )
    account = SqlStateView(env.session).account(verified)
    if account is None:
        return ToolOutcome(status="not_found")
    return ToolOutcome(
        status="ok", data={"account_status": account.status, "lock_reason": account.lock_reason}
    )


UNLOCK_ACCOUNT = ToolSpec(
    name="unlock_account",
    description=(
        "Mở khóa tài khoản đăng nhập của chính người dùng đã xác minh OTP trong hội thoại này "
        "(ví dụ tài khoản bị khóa do nhập sai mật khẩu nhiều lần). Không có tham số: "
        "tài khoản được xác định bởi hệ thống, không thể chọn tài khoản khác. Hệ thống có thể "
        "từ chối hoặc yêu cầu xác minh OTP; hãy giải thích kết quả cho người dùng theo gợi ý "
        "trong trường policy.hint."
    ),
    args_model=NoArgs,
    handler=_unlock_account,
    access="write",
    required_identity="otp",
    natural_key=_unlock_natural_key,
)

GET_MY_ACCOUNT_STATUS = ToolSpec(
    name="get_my_account_status",
    description=(
        "Xem trạng thái tài khoản (đang hoạt động hay bị khóa, lý do khóa) của người dùng đã "
        "xác minh OTP trong hội thoại này. Không có tham số; chỉ xem được tài khoản của chính "
        "người đã xác minh."
    ),
    args_model=NoArgs,
    handler=_get_my_account_status,
    access="read",
    required_identity="otp",
)

ACCOUNT_TOOLS: tuple[ToolSpec, ...] = (UNLOCK_ACCOUNT, GET_MY_ACCOUNT_STATUS)
