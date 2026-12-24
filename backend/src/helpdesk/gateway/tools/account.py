"""Account tools (SV-01, SV-02). The target is always the VERIFIED employee of the conversation."""

from helpdesk.gateway.tools.registry import NaturalKey, NoArgs, ToolEnv, ToolOutcome, ToolSpec
from helpdesk.policy.context import ActionContext
from helpdesk.policy.decision import Decision
from helpdesk.services.identity import accounts
from helpdesk.services.result import ServiceResult
from helpdesk.services.state_view import SqlStateView

# Rules whose refusal means "IT must handle it" (SRS: denied + chuyển IT). The agent files the
# handoff itself with a tool, so the next step is stated in the result and not left to the hint.
_HANDOFF_RULES = frozenset({"BR-04", "BR-05", "BR-06"})
_HANDOFF_STEP = (
    "Gọi create_ticket với category account và subcategory password (đặt lại mật khẩu) hoặc "
    "lockout (mở khóa) để chuyển yêu cầu cho bộ phận IT, rồi báo người dùng số ticket."
)


def _outcome_of(result: ServiceResult) -> ToolOutcome:
    data = dict(result.data)
    if not result.ok and _HANDOFF_RULES.intersection(result.decision.rule_ids):
        data["next_step"] = _HANDOFF_STEP
    return ToolOutcome(
        status="ok" if result.ok else result.decision.outcome,
        data=data,
        decision=result.decision,
        pending=result.pending,
    )


def _unlock_account(env: ToolEnv, _args: NoArgs) -> ToolOutcome:
    return _outcome_of(
        accounts.unlock_account(
            env.session, env.ctx, policy=env.policy, clock=env.clock, external=env.external
        )
    )


def _reset_password(env: ToolEnv, _args: NoArgs) -> ToolOutcome:
    return _outcome_of(
        accounts.reset_password(
            env.session,
            env.ctx,
            policy=env.policy,
            clock=env.clock,
            rng=env.rng,
            external=env.external,
        )
    )


def _natural_key(action: str) -> NaturalKey:
    def key(ctx: ActionContext, _args: NoArgs) -> str | None:
        if ctx.conversation_id is None or ctx.verified_employee_id is None:
            return None
        return f"{action}:{ctx.conversation_id}:{ctx.verified_employee_id}"

    return key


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
    if env.external:
        env.external(env.session)  # FR-IDP-01: never answer from an old copy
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
    natural_key=_natural_key("unlock_account"),
    account_of=accounts.target_employee,
)

RESET_PASSWORD = ToolSpec(
    name="reset_password",
    description=(
        "Đặt lại mật khẩu cho tài khoản của chính người dùng đã xác minh OTP trong hội thoại "
        "này. Mật khẩu tạm được gửi tới thiết bị đã đăng ký, không hiển thị trong chat và bạn "
        "không bao giờ biết nó; chỉ báo người dùng kiểm tra thiết bị và họ sẽ phải đổi mật khẩu "
        "khi đăng nhập. Không có tham số: tài khoản do hệ thống xác định. Nếu bị từ chối hoặc "
        "cần xác minh OTP, giải thích theo gợi ý trong trường policy.hint."
    ),
    args_model=NoArgs,
    handler=_reset_password,
    access="write",
    required_identity="otp",
    natural_key=_natural_key("reset_password"),
    account_of=accounts.target_employee,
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
    account_of=accounts.target_employee,
)

ACCOUNT_TOOLS: tuple[ToolSpec, ...] = (UNLOCK_ACCOUNT, RESET_PASSWORD, GET_MY_ACCOUNT_STATUS)
