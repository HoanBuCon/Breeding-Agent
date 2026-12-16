"""Node ``await_otp``: the thread waits here while the user types the code into its own box."""

from typing import Any

from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage
from langgraph.types import interrupt

from helpdesk.agent.spotlight import system_event
from helpdesk.agent.state import OTP_INPUT, AgentState

VERIFIED = "verified"
CANCELLED_BY_USER = "cancelled_by_user"
EXPIRED = "expired"

_EVENT_KIND = "identity_verification"
_VERIFIED_TEXT = "Người dùng đã xác minh danh tính thành công bằng mã OTP."
_CANCELLED_TEXT = (
    "Người dùng không nhập mã mà gửi tin nhắn mới nên bước xác minh đã bị hủy. "
    "Người dùng chưa được xác minh."
)
_EXPIRED_TEXT = "Mã xác minh đã hết hạn. Người dùng chưa được xác minh."
_FAILED_TEXT = "Xác minh danh tính không thành công. Người dùng chưa được xác minh."


def _event_text(status: str) -> str:
    return {
        VERIFIED: _VERIFIED_TEXT,
        CANCELLED_BY_USER: _CANCELLED_TEXT,
        EXPIRED: _EXPIRED_TEXT,
    }.get(status, _FAILED_TEXT)


def await_otp(state: AgentState) -> dict[str, Any]:
    """Nothing is written before ``interrupt``: the node starts again from its first line when
    the server resumes the thread, and the resume value is chosen by the server alone.

    The value is ``{"status": ..., "message": ...}``. ``message`` is the user's already
    filtered text when they typed something instead of the code; it is answered in the same turn.
    """
    resume = interrupt({"ui_action": OTP_INPUT})
    outcome = resume if isinstance(resume, dict) else {}
    status = str(outcome.get("status", "failed"))
    new_messages: list[AnyMessage] = [SystemMessage(system_event(_EVENT_KIND, _event_text(status)))]
    message = outcome.get("message")
    if isinstance(message, str) and message:
        new_messages.append(HumanMessage(message))
    return {"messages": new_messages, "pending_ui": None}
