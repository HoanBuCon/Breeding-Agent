"""Catalogue tools (SV-06..08): find a software or device item, request it.

``request_catalog_item`` has no natural key, for the same reason as ``request_access``: the
service answers a repeated call from the current state (``already_queued``,
``already_pending``) and a new request after a rejection must still work.
"""

from pydantic import BaseModel, ConfigDict, Field

from helpdesk.gateway.tools.registry import ToolEnv, ToolOutcome, ToolSpec
from helpdesk.models.enums import CatalogKind
from helpdesk.services.requests import catalog
from helpdesk.services.requests.approvals import MAX_JUSTIFICATION_CHARS


class SearchCatalogArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(
        min_length=1,
        max_length=catalog.MAX_QUERY_CHARS,
        description="Tên, tên gọi khác hoặc mã món, ví dụ 'photoshop' hoặc 'màn hình'.",
    )
    kind: CatalogKind | None = Field(
        default=None, description="Chỉ tìm phần mềm hoặc thiết bị; bỏ trống là cả hai."
    )


class RequestCatalogItemArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_code: str = Field(
        min_length=1, max_length=64, description="Mã món lấy từ kết quả search_catalog."
    )
    justification: str = Field(
        min_length=1,
        max_length=MAX_JUSTIFICATION_CHARS,
        description=(
            "Lý do cần món này, ghi đúng như người dùng nói, không thêm bớt. "
            "Phải hỏi người dùng nếu họ chưa nêu lý do."
        ),
    )


def _search_catalog(env: ToolEnv, args: SearchCatalogArgs) -> ToolOutcome:
    items = catalog.search_catalog(env.session, args.query, args.kind)
    return ToolOutcome(status="ok", data={"items": items})


def _request_catalog_item(env: ToolEnv, args: RequestCatalogItemArgs) -> ToolOutcome:
    result = catalog.request_item(
        env.session,
        env.ctx,
        item_code=args.item_code,
        justification=args.justification,
        policy=env.policy,
        clock=env.clock,
    )
    status = "ok" if result.ok else result.decision.outcome
    return ToolOutcome(status=status, data=result.data, decision=result.decision)


SEARCH_CATALOG = ToolSpec(
    name="search_catalog",
    description=(
        "Tra danh mục phần mềm và thiết bị theo tên, tên gọi khác hoặc mã, không phân biệt dấu. "
        "Kết quả có mã, tên, loại, danh mục và danh mục con để phân loại yêu cầu, chính sách "
        "(allowed: cấp thẳng, approval_required: cần duyệt, "
        "banned: bị cấm) và ghi chú. Danh sách rỗng nghĩa là món không có trong danh mục."
    ),
    args_model=SearchCatalogArgs,
    handler=_search_catalog,
    access="read",
    required_identity="login",
)

REQUEST_CATALOG_ITEM = ToolSpec(
    name="request_catalog_item",
    description=(
        "Yêu cầu một phần mềm hoặc thiết bị trong danh mục cho chính người dùng đã đăng nhập. "
        "Hệ thống tự quyết định: chuyển cho IT thực hiện (result=queued), hoặc tạo yêu cầu "
        "phê duyệt (status=needs_approval, result=pending_approval, có tên người duyệt), hoặc "
        "báo đã có yêu cầu (already_queued, already_pending). Món bị cấm hoặc vượt giới hạn "
        "thiết bị bị từ chối: giải thích theo policy.hint, không hứa trước kết quả duyệt. "
        "Nếu bị từ chối vì món không có trong danh mục, gọi create_ticket với type=inquiry, "
        "service_code=SV-08 để IT xem xét bổ sung."
    ),
    args_model=RequestCatalogItemArgs,
    handler=_request_catalog_item,
    access="write",
    required_identity="login",
)

CATALOG_TOOLS: tuple[ToolSpec, ...] = (SEARCH_CATALOG, REQUEST_CATALOG_ITEM)
