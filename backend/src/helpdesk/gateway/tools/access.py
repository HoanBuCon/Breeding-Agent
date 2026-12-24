"""Access tools (SV-03, SV-04): find a resource, request access, list what I have.

``request_access`` has no natural key on purpose. The key would have to be the ``action_hash``,
and a stored key answers ``already_done`` forever, also after a rejection or a revoked access
when the user legitimately asks again. The service already answers a repeated call from the
current state (``already_has_access``, ``already_pending``), so a re-run of the node writes nothing
twice and a new request after a rejection still works.
"""

from pydantic import BaseModel, ConfigDict, Field

from helpdesk.gateway.tools.registry import NoArgs, ToolEnv, ToolOutcome, ToolSpec
from helpdesk.services.requests import access
from helpdesk.services.requests.approvals import MAX_JUSTIFICATION_CHARS

MAX_SUMMARY = 500


class SearchResourcesArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(
        min_length=1,
        max_length=access.MAX_QUERY_CHARS,
        description="Tên hoặc mã tài nguyên cần tìm, ví dụ 'bảng lương' hoặc 'KT-BANGLUONG'.",
    )


class RequestAccessArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resource_code: str = Field(
        min_length=1,
        max_length=64,
        description="Mã tài nguyên lấy từ kết quả search_resources.",
    )
    justification: str = Field(
        min_length=1,
        max_length=MAX_JUSTIFICATION_CHARS,
        description=(
            "Lý do xin quyền, ghi đúng như người dùng nói, không thêm bớt hay tự viết lại. "
            "Chưa nêu lý do thì hỏi một lần; hỏi rồi mà vẫn không có thì ghi nguyên lời họ đã nói."
        ),
    )
    summary: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_SUMMARY,
        description=(
            "Một hai câu tóm tắt cho người duyệt: người dùng cần gì và điều họ tự khai mà hệ "
            "thống chưa kiểm chứng (ví dụ nói đã được đồng ý miệng). Không khuyên nên duyệt hay "
            "từ chối."
        ),
    )


def _search_resources(env: ToolEnv, args: SearchResourcesArgs) -> ToolOutcome:
    rows = access.search_resources(env.session, args.query)
    return ToolOutcome(status="ok", data={"resources": rows})


def _list_my_access(env: ToolEnv, _args: NoArgs) -> ToolOutcome:
    if env.external:
        env.external(env.session)  # FR-IDP-01: never answer from an old copy
    return ToolOutcome(status="ok", data={"access": access.list_my_access(env.session, env.ctx)})


def _request_access(env: ToolEnv, args: RequestAccessArgs) -> ToolOutcome:
    result = access.request_access(
        env.session,
        env.ctx,
        resource_code=args.resource_code,
        justification=args.justification,
        agent_summary=args.summary,
        policy=env.policy,
        clock=env.clock,
        external=env.external,
    )
    status = "ok" if result.ok else result.decision.outcome
    return ToolOutcome(
        status=status, data=result.data, decision=result.decision, pending=result.pending
    )


SEARCH_RESOURCES = ToolSpec(
    name="search_resources",
    description=(
        "Tìm tài nguyên (thư mục chia sẻ, VPN, kho mã nguồn, ứng dụng, hộp thư chung) theo tên "
        "hoặc mã, không phân biệt dấu. Kết quả có mã, tên, loại, độ nhạy và phòng sở hữu. "
        "Nếu có nhiều kết quả hoặc không chắc, hỏi lại người dùng muốn tài nguyên nào trước "
        "khi gọi request_access."
    ),
    args_model=SearchResourcesArgs,
    handler=_search_resources,
    access="read",
    required_identity="login",
)

REQUEST_ACCESS = ToolSpec(
    name="request_access",
    description=(
        "Xin quyền truy cập một tài nguyên cho chính người dùng đã đăng nhập; không thể xin "
        "giúp người khác. Hệ thống tự quyết định: cấp ngay (result=granted), hoặc tạo yêu cầu "
        "phê duyệt (status=needs_approval, result=pending_approval hoặc already_pending, có "
        "tên người duyệt, số phê duyệt, số ticket), hoặc báo đã có quyền (already_has_access). "
        "Tài nguyên nhạy cảm, khác phòng và hộp thư chung luôn cần duyệt; không hứa trước kết "
        "quả duyệt. Nếu bị từ chối, giải thích theo gợi ý trong policy.hint."
    ),
    args_model=RequestAccessArgs,
    handler=_request_access,
    access="write",
    required_identity="login",
    account_of=lambda ctx: ctx.effective_employee_id,
)

LIST_MY_ACCESS = ToolSpec(
    name="list_my_access",
    description=(
        "Liệt kê các tài nguyên người dùng đã đăng nhập đang có quyền truy cập, kèm cách được "
        "cấp. Không có tham số."
    ),
    args_model=NoArgs,
    handler=_list_my_access,
    access="read",
    required_identity="login",
    account_of=lambda ctx: ctx.effective_employee_id,
)

ACCESS_TOOLS: tuple[ToolSpec, ...] = (SEARCH_RESOURCES, REQUEST_ACCESS, LIST_MY_ACCESS)
