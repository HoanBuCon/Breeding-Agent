"""``consult_documents``: answers from the documents the requester may read (SV-12, SV-13)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from helpdesk.agent.doc_qa import DocQa, DocQaAnswer
from helpdesk.agent.tools.registry import Handler, ToolEnv, ToolOutcome, ToolSpec

MAX_QUESTION_CHARS = 1000
SCORE_DIGITS = 4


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


def build_consult_documents_tool(doc_qa: DocQa) -> ToolSpec:
    return ToolSpec(
        name="consult_documents",
        description=(
            "Tra cứu tài liệu nội bộ (hướng dẫn IT, chính sách, quy trình) để trả lời câu hỏi. "
            "Chỉ tìm trong tài liệu người dùng hiện tại được phép xem; hệ thống tự xác định, "
            "bạn không chọn được. Kết quả gồm bản nháp câu trả lời, trạng thái "
            "(answered, partial, not_found) và các trích dẫn kèm tiêu đề, mục, câu trích. "
            "Chỉ nêu cho người dùng những gì có trong kết quả; nếu not_found hoặc partial thì "
            "nói rõ phần chưa có và có thể đề nghị tạo phiếu hỗ trợ."
        ),
        args_model=ConsultDocumentsArgs,
        handler=_handler(doc_qa),
        access="read",
        required_identity="anon",
        retrieves_documents=True,
    )


def _handler(doc_qa: DocQa) -> Handler:
    def consult(env: ToolEnv, args: ConsultDocumentsArgs) -> ToolOutcome:
        answer = doc_qa.answer(env.ctx, args.question, args.purpose)
        status = "not_found" if answer.status == "not_found" else "ok"
        return ToolOutcome(
            status, _data(answer), prompt_tokens=answer.prompt_tokens, trace=_trace(answer)
        )

    return consult


def _data(answer: DocQaAnswer) -> dict[str, object]:
    """Draft and short quotes only: whole passages are not stored in ``tool_invocations``.

    The refs and scores are the record BR-20 later checks citations against.
    """
    return {
        "answer_status": answer.status,
        "draft_answer": answer.answer,
        "citations": [
            {"ref": c.ref, "title": c.title, "heading": c.heading, "quote": c.quote}
            for c in answer.citations
        ],
        "missing": list(answer.missing),
        "citation_warning": answer.citation_warning,
        "retrieved": [
            {"ref": ref, "score": round(score, SCORE_DIGITS)}
            for ref, score in answer.scores.items()
        ],
    }


def _trace(answer: DocQaAnswer) -> dict[str, object]:
    """What the model does not need but the record keeps: the mode that ran, every stage score."""
    return {
        "doc_qa_mode": answer.mode,
        "ideas": answer.ideas,
        "searches": answer.searches,
        "rewrite_rounds": answer.rewrite_rounds,
        "retrieval_mode": answer.retrieval_mode,
        "stage_scores": {
            ref: {stage: round(value, SCORE_DIGITS) for stage, value in stages.items()}
            for ref, stages in answer.stage_scores.items()
        },
    }
