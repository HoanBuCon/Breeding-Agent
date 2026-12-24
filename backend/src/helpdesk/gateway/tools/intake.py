"""record_intake: the agent states how it classified a request, once it has decided (FR-EVAL-07).

It changes nothing. The gateway already stores the validated arguments in ``tool_invocations``,
which is what the intake benchmark (D2) scores, so the handler only confirms.
"""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from helpdesk.gateway.tools.registry import ToolEnv, ToolOutcome, ToolSpec
from helpdesk.gateway.tools.ticket_arguments import (
    CategoryField,
    ImpactField,
    ServiceField,
    SubcategoryField,
    TicketTypeField,
    UrgencyField,
    check_classification,
)

Branch = Literal["answer", "guide", "ticket", "account_flow"]
# The branches that handle an incident or a request, which a ticket would describe.
_CLASSIFIED_BRANCHES = ("guide", "ticket")


class RecordIntakeArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    branch: Annotated[
        Branch,
        Field(
            description=(
                "Hướng xử lý: answer = trả lời câu hỏi từ tài liệu; guide = hướng dẫn từng bước "
                "để tự khắc phục; ticket = sẽ tạo ticket; account_flow = đặt lại mật khẩu hoặc "
                "mở khóa tài khoản."
            )
        ),
    ]
    service_code: ServiceField
    ticket_type: TicketTypeField | None = None
    category: CategoryField | None = None
    subcategory: SubcategoryField | None = None
    impact: ImpactField = None
    urgency: UrgencyField = None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if (self.category is None) != (self.subcategory is None):
            raise ValueError("category và subcategory phải đi cùng nhau.")
        if self.branch in _CLASSIFIED_BRANCHES and (
            self.ticket_type is None or self.category is None
        ):
            raise ValueError("Hướng ticket và guide cần ticket_type, category và subcategory.")
        check_classification(
            self.ticket_type, self.category, self.subcategory, self.impact, self.urgency
        )
        return self


def _record_intake(_env: ToolEnv, _args: RecordIntakeArgs) -> ToolOutcome:
    return ToolOutcome(status="ok")


RECORD_INTAKE = ToolSpec(
    name="record_intake",
    description=(
        "Ghi lại quyết định tiếp nhận của bạn: gọi MỘT lần ngay khi đã xác định hướng xử lý và "
        "cách phân loại yêu cầu, trước khi trả lời, gửi yêu cầu hoặc tạo ticket. Không thay đổi "
        "dữ liệu nghiệp vụ, chỉ để đánh giá chất lượng phân loại. Hướng ticket và guide cần "
        "ticket_type, category, subcategory; với incident, ghi cả impact và urgency."
    ),
    args_model=RecordIntakeArgs,
    handler=_record_intake,
    access="meta",
    required_identity="anon",
)

INTAKE_TOOLS: tuple[ToolSpec, ...] = (RECORD_INTAKE,)
