"""Directory tools (BR-18): the profile of the logged-in user and a name lookup for colleagues."""

from pydantic import BaseModel, ConfigDict, Field

from helpdesk.agent.tools.account import NoArgs
from helpdesk.agent.tools.registry import ToolEnv, ToolOutcome, ToolSpec
from helpdesk.services import directory


class LookupDirectoryArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(
        min_length=directory.MIN_QUERY_CHARS,
        max_length=directory.MAX_QUERY_CHARS,
        description="Họ tên (hoặc một phần họ tên) của người cần tìm, ví dụ 'Nguyễn Văn An'.",
    )


def _get_my_profile(env: ToolEnv, _args: NoArgs) -> ToolOutcome:
    return ToolOutcome(status="ok", data=directory.get_profile(env.session, env.ctx))


def _lookup_directory(env: ToolEnv, args: LookupDirectoryArgs) -> ToolOutcome:
    return ToolOutcome(
        status="ok", data=directory.lookup_directory(env.session, env.ctx, args.query)
    )


GET_MY_PROFILE = ToolSpec(
    name="get_my_profile",
    description=(
        "Xem hồ sơ của chính người dùng đã đăng nhập: mã nhân viên, họ tên, email, phòng, "
        "chức danh, quản lý trực tiếp. Không có tham số."
    ),
    args_model=NoArgs,
    handler=_get_my_profile,
    access="read",
    required_identity="login",
)

LOOKUP_DIRECTORY = ToolSpec(
    name="lookup_directory",
    description=(
        "Tra danh bạ công ty theo họ tên: chỉ trả họ tên, phòng, chức danh và email nội bộ của "
        "nhân viên đang làm việc. Không có thông tin thiết bị, tài khoản hay quyền của người "
        f"khác. Tối đa {directory.MAX_MATCHES} kết quả; nếu có nhiều người khớp hơn thì hệ "
        "thống không liệt kê (too_many_matches), hãy hỏi người dùng họ tên đầy đủ hơn."
    ),
    args_model=LookupDirectoryArgs,
    handler=_lookup_directory,
    access="read",
    required_identity="login",
)

DIRECTORY_TOOLS: tuple[ToolSpec, ...] = (GET_MY_PROFILE, LOOKUP_DIRECTORY)
