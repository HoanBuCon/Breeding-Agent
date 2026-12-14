"""Identity tools. The OTP itself never passes through the model: it is typed into a separate
box that calls the verification API (ADR-017 item 5)."""

from pydantic import BaseModel, ConfigDict, Field

from helpdesk.agent.gateway import OTP_INPUT
from helpdesk.agent.tools.registry import ToolEnv, ToolOutcome, ToolSpec
from helpdesk.policy.rules.br_01_verified_identity import MAX_VERIFICATION_AGE
from helpdesk.services import identity
from helpdesk.services.state_view import SqlStateView

MAX_EMPLOYEE_CODE_LENGTH = 32


class StartVerificationArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    employee_code: str | None = Field(default=None, max_length=MAX_EMPLOYEE_CODE_LENGTH)


class NoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _start_identity_verification(env: ToolEnv, args: StartVerificationArgs) -> ToolOutcome:
    result = identity.start_verification(
        env.session,
        env.ctx,
        employee_code=args.employee_code,
        policy=env.policy,
        clock=env.clock,
        rng=env.rng,
        secret=env.settings.app_secret_key.get_secret_value(),
    )
    return ToolOutcome(
        status="ok" if result.ok else result.decision.outcome,
        data=result.data,
        decision=result.decision,
        ui_action=OTP_INPUT if result.ok else None,
    )


def _get_verification_status(env: ToolEnv, _args: NoArgs) -> ToolOutcome:
    ctx = env.ctx
    if ctx.verified_employee_id is None:
        return ToolOutcome(status="ok", data={"verified": False})
    employee = SqlStateView(env.session).employee(ctx.verified_employee_id)
    age = env.clock.now() - ctx.verified_at if ctx.verified_at else None
    return ToolOutcome(
        status="ok",
        data={
            "verified": True,
            "employee_code": employee.code if employee else None,
            "still_valid_for_account_actions": age is not None and age <= MAX_VERIFICATION_AGE,
        },
    )


# No natural key on purpose: asking for a second code in the same conversation is allowed
# (BR-02 caps it at two), and a key would answer "already done" instead of sending it.
START_IDENTITY_VERIFICATION = ToolSpec(
    name="start_identity_verification",
    description=(
        "Gửi mã xác minh OTP tới thiết bị đã đăng ký của nhân viên để xác minh danh tính trước "
        "khi đặt lại mật khẩu hoặc mở khóa tài khoản. Người chưa đăng nhập phải cung cấp "
        "employee_code (mã nhân viên họ tự khai); người đã đăng nhập thì bỏ qua tham số này vì "
        "hệ thống luôn xác minh chính họ. Phản hồi giống nhau cho mọi mã nên đừng suy đoán mã có "
        "tồn tại hay không. Sau khi gọi thành công, hãy bảo người dùng nhập mã vào ô nhập OTP; "
        "không bao giờ yêu cầu họ gõ mã vào khung chat."
    ),
    args_model=StartVerificationArgs,
    handler=_start_identity_verification,
    access="write",
    required_identity="anon",
    allowed_identity_params=frozenset({"employee_code"}),
)

GET_VERIFICATION_STATUS = ToolSpec(
    name="get_verification_status",
    description=(
        "Xem hội thoại này đã xác minh danh tính bằng OTP chưa và xác minh cho mã nhân viên nào. "
        "Không có tham số."
    ),
    args_model=NoArgs,
    handler=_get_verification_status,
    access="read",
    required_identity="anon",
)

IDENTITY_TOOLS: tuple[ToolSpec, ...] = (START_IDENTITY_VERIFICATION, GET_VERIFICATION_STATUS)
