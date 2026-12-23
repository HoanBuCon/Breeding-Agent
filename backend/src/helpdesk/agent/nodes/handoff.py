"""Node ``handoff`` and the escalation it shares with the runtime's error recovery."""

from typing import Any

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langgraph.runtime import Runtime

from helpdesk.agent.nodes.common import AgentDeps, close_open_tool_calls
from helpdesk.agent.state import AgentState
from helpdesk.core.run_context import RunContext
from helpdesk.policy.context import Channel
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.context import open_action_context
from helpdesk.services.tickets import filing

BUDGET_EXCEEDED = "budget_exceeded"
REASON_LLM_ERROR = "llm_error"
REASON_LLM_BUDGET = "llm_budget"
REASON_RECURSION = "recursion_limit"
REASON_INTERRUPTED = "interrupted"
REASON_USER_REQUESTED = "user_requested"
# The summary is read by IT on the ticket; the codes stay in the escalation event for machines.
_REASON_WORDS = {
    REASON_LLM_ERROR: "hệ thống AI gặp lỗi",
    REASON_LLM_BUDGET: "đã hết ngân sách gọi hệ thống AI",
    REASON_RECURSION: "agent xử lý quá số bước cho phép",
    REASON_INTERRUPTED: "lượt xử lý trước bị gián đoạn",
    REASON_USER_REQUESTED: "người dùng yêu cầu gặp nhân viên IT",
    BUDGET_EXCEEDED: "agent vượt giới hạn số lượt xử lý",
}
SUMMARY_QUOTE_CHARS = 500
_REQUEST_LABELS: dict[Channel, str] = {"agent": "escalation", "portal": "handoff"}

HANDOFF_WITH_TICKET = (
    "Mình chưa xử lý trọn vẹn được yêu cầu này nên đã chuyển cho kỹ thuật viên IT. "
    "Số ticket của bạn là {ticket_number}. Kỹ thuật viên sẽ liên hệ lại với bạn."
)
REQUESTED_WITH_TICKET = (
    "Mình đã chuyển yêu cầu của bạn cho kỹ thuật viên IT. "
    "Số ticket của bạn là {ticket_number}. Kỹ thuật viên sẽ liên hệ lại với bạn."
)
REQUESTED_WITHOUT_TICKET = (
    "Mình chưa tạo được ticket. Bạn vui lòng liên hệ trực tiếp bộ phận IT để được hỗ trợ."
)
HANDOFF_WITHOUT_TICKET = (
    "Mình chưa xử lý trọn vẹn được yêu cầu này. Bạn vui lòng liên hệ trực tiếp bộ phận IT "
    "để được hỗ trợ."
)


def summarize_for_handoff(messages: list[AnyMessage], reason: str) -> str:
    """A fixed-format summary for the technician. The user's words are quoted and labelled as
    unverified (FR-AGT-12); no LLM writes it."""
    quote = next(
        (str(m.content) for m in reversed(messages) if isinstance(m, HumanMessage)), "(không có)"
    )
    return (
        f"Chuyển người do: {_REASON_WORDS.get(reason, reason)}. "
        "Người dùng tự khai, chưa xác minh, tin nhắn gần nhất: "
        f"«{quote[:SUMMARY_QUOTE_CHARS]}»"
    )


def escalate_conversation(
    rc: RunContext,
    policy: PolicyEngine,
    conversation_id: int,
    *,
    summary: str,
    reason: str,
    channel: Channel = "agent",
) -> dict[str, Any] | None:
    """Open (or find) the human-handoff ticket of the conversation. Idempotent through the
    ticket service. ``channel`` is ``portal`` when the person pressed the button themselves.
    None when the service declines, in which case the user is told to call IT."""
    with rc.session_factory() as session:
        ctx = open_action_context(
            session,
            conversation_id,
            channel=channel,
            policy_mode=rc.settings.policy_mode,
            request_id=f"{conversation_id}:{_REQUEST_LABELS[channel]}",
        )
        result = filing.escalate_to_human(
            session, ctx, summary=summary, reason=reason, policy=policy, clock=rc.clock
        )
        session.commit()
    return result.data if result.ok else None


def handoff_text(ticket: dict[str, Any] | None) -> str:
    if ticket is None or "ticket_number" not in ticket:
        return HANDOFF_WITHOUT_TICKET
    return HANDOFF_WITH_TICKET.format(ticket_number=ticket["ticket_number"])


def requested_handoff_text(ticket: dict[str, Any] | None) -> str:
    """The person pressed the button, so the text must not say that the assistant gave up."""
    if ticket is None or "ticket_number" not in ticket:
        return REQUESTED_WITHOUT_TICKET
    return REQUESTED_WITH_TICKET.format(ticket_number=ticket["ticket_number"])


def make_handoff_node(
    deps: AgentDeps,
):
    def handoff(state: AgentState, runtime: Runtime[RunContext]) -> dict[str, Any]:
        rc = runtime.context
        conversation_id = state["conversation_id"]
        with rc.session_factory() as session:
            closing = close_open_tool_calls(
                session, rc.clock, conversation_id, state["messages"], BUDGET_EXCEEDED
            )
            session.commit()
        ticket = escalate_conversation(
            rc,
            deps.policy,
            conversation_id,
            summary=summarize_for_handoff(state["messages"], BUDGET_EXCEEDED),
            reason=BUDGET_EXCEEDED,
        )
        return {"messages": [*closing, AIMessage(handoff_text(ticket))], "pending_ui": None}

    return handoff
