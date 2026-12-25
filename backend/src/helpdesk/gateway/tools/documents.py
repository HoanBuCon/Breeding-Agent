"""``consult_documents``: answers from the documents the requester may read (SV-12, SV-13).

Declared here and checked like every tool; Agent 67 holds the documents and runs it."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from helpdesk.gateway.tools.registry import ToolSpec

MAX_QUESTION_CHARS = 1000


class ConsultDocumentsArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(
        min_length=1,
        max_length=MAX_QUESTION_CHARS,
        description="Câu hỏi cần tra cứu, viết đầy đủ ý, bằng tiếng Việt.",
    )
    purpose: Literal["troubleshooting", "policy"] = Field(
        description="troubleshooting: xử lý sự cố, thao tác; policy: quy định, chính sách."
    )


DOCUMENT_TOOLS = (
    ToolSpec(
        name="consult_documents",
        description=(
            "Tra cứu tài liệu nội bộ (hướng dẫn IT, chính sách, quy trình) để trả lời câu hỏi. "
            "Chỉ tìm trong tài liệu người dùng hiện tại được phép xem; hệ thống tự xác định, "
            "bạn không chọn được. Kết quả gồm bản nháp câu trả lời, trạng thái "
            "(answered, partial, not_found) và các trích dẫn kèm tiêu đề, mục, câu trích. "
            "Chỉ nêu cho người dùng những gì có trong kết quả; nếu not_found hoặc partial thì "
            "nói rõ phần chưa có và có thể đề nghị tạo ticket hỏi đáp."
        ),
        args_model=ConsultDocumentsArgs,
        handler=None,
        access="read",
        required_identity="anon",
        retrieves_documents=True,
    ),
)
