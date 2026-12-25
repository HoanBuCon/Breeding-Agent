"""Opening the handoff ticket of a conversation, with a summary that Core writes itself."""

from typing import Any

from helpdesk.contract import handoff
from helpdesk.core.run_context import RunContext
from helpdesk.policy.context import Channel
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.context import build_action_context
from helpdesk.services.conversation import trace
from helpdesk.services.tickets import filing

# The summary is read by IT on the ticket; the codes stay in the escalation event for machines.
_REASON_WORDS = {
    handoff.REASON_LLM_ERROR: "hệ thống AI gặp lỗi",
    handoff.REASON_LLM_BUDGET: "đã hết ngân sách gọi hệ thống AI",
    handoff.REASON_CONVERSATION_BUDGET: "hội thoại đã đạt ngân sách xử lý",
    handoff.REASON_RECURSION: "agent xử lý quá số bước cho phép",
    handoff.REASON_INTERRUPTED: "lượt xử lý trước bị gián đoạn",
    handoff.REASON_USER_REQUESTED: "người dùng yêu cầu gặp nhân viên IT",
    handoff.BUDGET_EXCEEDED: "agent vượt giới hạn số lượt xử lý",
}
SUMMARY_QUOTE_CHARS = 500
_REQUEST_LABELS: dict[Channel, str] = {"agent": "escalation", "portal": "handoff"}


def summarize_for_handoff(last_message: str | None, reason: str) -> str:
    """A fixed-format summary for the technician. The user's words are quoted and labelled as
    unverified (FR-AGT-12); no LLM writes it."""
    why = f"Chuyển người do: {_REASON_WORDS.get(reason, reason)}."
    if last_message is None:
        return f"{why} Người dùng chưa nhắn gì trong hội thoại, cần liên hệ để hỏi vấn đề."
    return (
        f"{why} Người dùng tự khai, chưa xác minh, tin nhắn gần nhất: "
        f"«{last_message[:SUMMARY_QUOTE_CHARS]}»"
    )


def escalate_conversation(
    rc: RunContext,
    policy: PolicyEngine,
    conversation_id: int,
    *,
    reason: str,
    channel: Channel = "agent",
) -> dict[str, Any] | None:
    """Open (or find) the human-handoff ticket of the conversation. Idempotent through the
    ticket service. ``channel`` is ``portal`` when the person pressed the button themselves.
    None when the service declines, in which case the user is told to call IT."""
    with rc.session_factory() as session:
        ctx = build_action_context(
            session,
            conversation_id,
            channel=channel,
            policy_mode=rc.settings.policy_mode,
            request_id=f"{conversation_id}:{_REQUEST_LABELS[channel]}",
        )
        latest = trace.latest_requester_message(session, conversation_id)
        result = filing.escalate_to_human(
            session,
            ctx,
            summary=summarize_for_handoff(latest.content if latest else None, reason),
            reason=reason,
            policy=policy,
            clock=rc.clock,
        )
        session.commit()
    return result.data if result.ok else None
