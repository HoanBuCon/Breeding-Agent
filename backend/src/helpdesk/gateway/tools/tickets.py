"""Ticket tools: create_ticket, escalate_to_human, get_my_tickets, add_to_ticket,
reopen_my_ticket, record_self_resolved_incident (SV-12, FR-CHAT-03, FR-TKT-01, FR-TKT-06,
FR-TKT-08, FR-TKT-10).

Only the last has a natural key. For the others the unique index on open tickets per
(conversation, service) is the idempotency, and a repeated call answers with ``already_done``.
``add_to_ticket`` finds the same words on the ticket.
A repeated reopen is answered by the ticket no longer being ``resolved``.
"""

from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from helpdesk.gateway.tools.registry import ToolEnv, ToolOutcome, ToolSpec
from helpdesk.gateway.tools.ticket_arguments import (
    MAX_DESCRIPTION,
    MAX_REASON,
    MAX_STEPS,
    MAX_SUBJECT,
    MAX_TICKET_NUMBER,
    UNVERIFIED_NOTE,
    CategoryField,
    ImpactField,
    ServiceField,
    SubcategoryField,
    TicketTypeField,
    UrgencyField,
    check_classification,
)
from helpdesk.models.enums import TicketStatus, TicketType
from helpdesk.policy.context import ActionContext
from helpdesk.services.desk import ticket_lifecycle, ticket_reply
from helpdesk.services.result import ServiceResult
from helpdesk.services.tickets import filing
from helpdesk.services.tickets.filing import TicketDraft

Text = StringConstraints(strip_whitespace=True, min_length=1)


class CreateTicketArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: TicketTypeField
    service_code: ServiceField
    category: CategoryField
    subcategory: SubcategoryField
    subject: Annotated[str, Text, Field(max_length=MAX_SUBJECT, description="Tiêu đề ngắn gọn.")]
    description: Annotated[
        str,
        Text,
        Field(max_length=MAX_DESCRIPTION, description="Mô tả vấn đề theo lời người dùng."),
    ]
    impact: ImpactField = None
    urgency: UrgencyField = None
    steps_tried: Annotated[
        str | None,
        Field(max_length=MAX_STEPS, description="Các bước đã hướng dẫn hoặc người dùng đã thử."),
    ] = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        check_classification(self.type, self.category, self.subcategory, self.impact, self.urgency)
        return self


class SelfResolvedArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: CategoryField
    subcategory: SubcategoryField
    subject: Annotated[str, Text, Field(max_length=MAX_SUBJECT, description="Tiêu đề ngắn gọn.")]
    description: Annotated[
        str,
        Text,
        Field(max_length=MAX_DESCRIPTION, description="Mô tả vấn đề theo lời người dùng."),
    ]
    impact: ImpactField = None
    urgency: UrgencyField = None
    steps_done: Annotated[
        str,
        Text,
        Field(max_length=MAX_STEPS, description="Các bước người dùng nói đã làm và đã hết lỗi."),
    ]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        check_classification(
            TicketType.INCIDENT, self.category, self.subcategory, self.impact, self.urgency
        )
        return self


class EscalateArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: Annotated[
        str,
        Text,
        Field(
            max_length=MAX_DESCRIPTION,
            description="Tóm tắt hội thoại và các bước đã thử cho kỹ thuật viên.",
        ),
    ]
    reason: Annotated[
        str,
        Text,
        Field(max_length=MAX_REASON, description="Lý do cần người thật, ví dụ người dùng yêu cầu."),
    ]


class GetMyTicketsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Annotated[
        TicketStatus | None,
        Field(description="Chỉ lấy ticket ở trạng thái này; bỏ trống là tất cả."),
    ] = None


class AddToTicketArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_number: Annotated[
        str, Text, Field(max_length=MAX_TICKET_NUMBER, description="Số ticket, ví dụ INC-000123.")
    ]
    quote: Annotated[
        str,
        Text,
        Field(
            max_length=ticket_reply.MAX_REPLY_CHARS,
            description=(
                "Chép nguyên văn một đoạn liền nhau người dùng đã gõ trong hội thoại này, giữ cả "
                "lỗi gõ và chữ viết tắt; không tóm tắt, không thêm chữ."
            ),
        ),
    ]
    summary: Annotated[
        str,
        Text,
        Field(
            max_length=MAX_DESCRIPTION,
            description=(
                "Tóm tắt lại toàn bộ vấn đề tới lúc này cho kỹ thuật viên: điều đã biết khi tạo "
                "ticket cộng thông tin mới. Chỉ ghi điều người dùng đã nói, không suy đoán "
                "nguyên nhân."
            ),
        ),
    ]


class ReopenArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_number: Annotated[
        str, Text, Field(max_length=MAX_TICKET_NUMBER, description="Số ticket, ví dụ INC-000123.")
    ]
    reason: Annotated[
        str,
        Text,
        Field(
            max_length=MAX_REASON,
            description="Vì sao vấn đề chưa được giải quyết, theo lời người dùng.",
        ),
    ]


# The old ticket is returned as it was. Without this the model tells the user that what they just
# added is on the ticket (VD-194).
_NOTHING_ADDED = (
    "Ticket đã có từ trước và giữ nguyên. Nội dung của lần gọi này KHÔNG được ghi vào ticket: "
    "không nói với người dùng là đã bổ sung hay cập nhật. Họ có thông tin mới cho ticket thì dùng "
    "add_to_ticket."
)


def _steps_note(steps_tried: str | None) -> str | None:
    return f"Các bước đã thử: {steps_tried}" if steps_tried else None


def _ticket_outcome(result: ServiceResult, *, reused: bool) -> ToolOutcome:
    if not reused:
        return ToolOutcome(status="ok", data=result.data, decision=result.decision)
    return ToolOutcome(
        status="already_done",
        data={**result.data, "note": _NOTHING_ADDED},
        decision=result.decision,
    )


def _create_ticket(env: ToolEnv, args: CreateTicketArgs) -> ToolOutcome:
    draft = TicketDraft(
        type=args.type,
        service_code=args.service_code,
        category=args.category,
        subcategory=args.subcategory,
        subject=args.subject,
        description=args.description,
        impact=args.impact,
        urgency=args.urgency,
        agent_summary=_steps_note(args.steps_tried),
    )
    result = filing.create_ticket(env.session, env.ctx, draft, policy=env.policy, clock=env.clock)
    if not result.ok:
        return ToolOutcome(status=result.decision.outcome, decision=result.decision)
    return _ticket_outcome(result, reused=result.data["already_existed"])


def _record_self_resolved(env: ToolEnv, args: SelfResolvedArgs) -> ToolOutcome:
    draft = TicketDraft(
        type=TicketType.INCIDENT,
        service_code="SV-12",
        category=args.category,
        subcategory=args.subcategory,
        subject=args.subject,
        description=args.description,
        impact=args.impact,
        urgency=args.urgency,
        agent_summary=f"Người dùng tự khắc phục được. Các bước đã làm: {args.steps_done}",
    )
    result = filing.record_self_resolved_incident(
        env.session, env.ctx, draft, policy=env.policy, clock=env.clock
    )
    if not result.ok:
        return ToolOutcome(status=result.decision.outcome, decision=result.decision)
    return ToolOutcome(status="ok", data=result.data, decision=result.decision)


def _self_resolved_key(ctx: ActionContext, args: SelfResolvedArgs) -> str | None:
    """One record per incident: the unique index on open tickets does not see resolved ones."""
    if ctx.conversation_id is None:
        return None
    return (
        f"record_self_resolved_incident:{ctx.conversation_id}:"
        f"{args.category.value}:{args.subcategory}"
    )


def _escalate(env: ToolEnv, args: EscalateArgs) -> ToolOutcome:
    result = filing.escalate_to_human(
        env.session,
        env.ctx,
        summary=args.summary,
        reason=args.reason,
        policy=env.policy,
        clock=env.clock,
    )
    if not result.ok:
        return ToolOutcome(status=result.decision.outcome, decision=result.decision)
    return _ticket_outcome(result, reused=result.data["already_escalated"])


def _get_my_tickets(env: ToolEnv, args: GetMyTicketsArgs) -> ToolOutcome:
    rows = filing.list_my_tickets(env.session, env.ctx, status=args.status)
    return ToolOutcome(status="ok", data={"tickets": rows})


def _add_to_ticket(env: ToolEnv, args: AddToTicketArgs) -> ToolOutcome:
    result = ticket_reply.pass_on_to_ticket(
        env.session,
        env.ctx,
        args.ticket_number,
        args.quote,
        args.summary,
        policy=env.policy,
        clock=env.clock,
        secret=env.settings.app_secret_key.get_secret_value(),
    )
    status = "already_done" if result.data["already_added"] else "ok"
    return ToolOutcome(status=status, data=result.data, decision=result.decision)


def _reopen_my_ticket(env: ToolEnv, args: ReopenArgs) -> ToolOutcome:
    result = ticket_lifecycle.reopen_ticket(
        env.session,
        env.ctx,
        args.ticket_number,
        args.reason,
        policy=env.policy,
        clock=env.clock,
    )
    if not result.ok:
        return ToolOutcome(status=result.decision.outcome, decision=result.decision)
    return ToolOutcome(status="ok", data=result.data, decision=result.decision)


CREATE_TICKET = ToolSpec(
    name="create_ticket",
    description=(
        "Tạo ticket cho IT khi sự cố chưa tự khắc phục được hoặc người dùng cần một yêu cầu "
        "không có công cụ riêng. Danh tính người yêu cầu do hệ thống ghi, không nhập. "
        "Với incident bắt buộc có impact và urgency; hệ thống tự tính ưu tiên (người chưa xác "
        "minh danh tính bị giới hạn ưu tiên) nên không cần hứa ưu tiên hay thời hạn. "
        "Mỗi dịch vụ chỉ có một ticket đang mở trong một hội thoại: gọi lại sẽ trả ticket cũ. "
        "Kết quả có số ticket, ưu tiên, nhóm xử lý và hạn SLA để báo lại cho người dùng. "
        + UNVERIFIED_NOTE
    ),
    args_model=CreateTicketArgs,
    handler=_create_ticket,
    access="write",
    required_identity="anon",
)

ESCALATE_TO_HUMAN = ToolSpec(
    name="escalate_to_human",
    description=(
        "Chuyển cho kỹ thuật viên khi người dùng muốn gặp người thật, hoặc bạn không thể giải "
        "quyết. Nếu hội thoại đã có ticket đang mở thì ticket đó được đánh dấu chuyển cấp, "
        "chưa có thì hệ thống tạo ticket mới. Gọi lại không tạo thêm. Kết quả có số ticket. "
        + UNVERIFIED_NOTE
    ),
    args_model=EscalateArgs,
    handler=_escalate,
    access="write",
    required_identity="anon",
)

GET_MY_TICKETS = ToolSpec(
    name="get_my_tickets",
    description=(
        "Xem các ticket do chính người dùng đã đăng nhập yêu cầu (mới nhất trước, tối đa 20): "
        "số ticket, trạng thái, ưu tiên, nhóm xử lý, hạn SLA, tiêu đề."
    ),
    args_model=GetMyTicketsArgs,
    handler=_get_my_tickets,
    access="read",
    required_identity="login",
)

ADD_TO_TICKET = ToolSpec(
    name="add_to_ticket",
    description=(
        "Ghi thêm lời người dùng vào một ticket đang mở để kỹ thuật viên đọc: ticket tạo trong "
        "hội thoại này, hoặc ticket của chính họ khi đã đăng nhập. Dùng khi họ cho biết thông "
        "tin mới sau khi ticket đã tạo. Máy chủ đối chiếu với tin nhắn của họ và từ chối đoạn "
        "không phải nguyên văn. Tóm tắt chỉ kỹ thuật viên đọc. Không đổi mô tả gốc, ưu tiên, nhóm "
        "xử lý hay nội dung yêu cầu phê duyệt."
    ),
    args_model=AddToTicketArgs,
    handler=_add_to_ticket,
    access="write",
    required_identity="anon",
)

REOPEN_MY_TICKET = ToolSpec(
    name="reopen_my_ticket",
    description=(
        "Mở lại ticket của chính người dùng đã đăng nhập khi vấn đề chưa được giải quyết. "
        "Chỉ ticket đang ở trạng thái resolved và trong "
        f"{ticket_lifecycle.AUTO_CLOSE_WORKING_DAYS} ngày làm việc kể từ khi được giải quyết; "
        "quá hạn thì ticket đã tự đóng, hãy tạo yêu cầu mới. Ticket quay lại hàng đợi của IT."
    ),
    args_model=ReopenArgs,
    handler=_reopen_my_ticket,
    access="write",
    required_identity="login",
)

RECORD_SELF_RESOLVED_INCIDENT = ToolSpec(
    name="record_self_resolved_incident",
    description=(
        "Lưu vết một sự cố người dùng đã tự khắc phục được. Chỉ gọi sau khi người dùng xác nhận "
        "bằng lời của họ rằng lỗi đã hết sau khi làm các bước. Không gọi khi họ chưa báo kết "
        "quả, mới chỉ định thử, hoặc lỗi chỉ hết một phần: khi đó tiếp tục hỗ trợ hoặc dùng "
        "create_ticket. Kết quả chỉ là bản ghi ở trạng thái resolved, IT không xử lý gì thêm. "
        + UNVERIFIED_NOTE
    ),
    args_model=SelfResolvedArgs,
    handler=_record_self_resolved,
    access="write",
    required_identity="anon",
    natural_key=_self_resolved_key,
)

TICKET_TOOLS: tuple[ToolSpec, ...] = (
    CREATE_TICKET,
    ESCALATE_TO_HUMAN,
    GET_MY_TICKETS,
    ADD_TO_TICKET,
    REOPEN_MY_TICKET,
    RECORD_SELF_RESOLVED_INCIDENT,
)
