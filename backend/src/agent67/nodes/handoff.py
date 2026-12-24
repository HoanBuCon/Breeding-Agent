"""Node ``handoff``: the turn goes to a technician. Core opens the ticket and writes its summary."""

from typing import Any

from langchain_core.messages import AIMessage
from langgraph.runtime import Runtime

from agent67.context import GraphContext
from agent67.nodes.common import AgentDeps, close_open_tool_calls
from agent67.state import AgentState
from helpdesk.contract.handoff import BUDGET_EXCEEDED

HANDOFF_WITH_TICKET = (
    "Mình chưa xử lý trọn vẹn được yêu cầu này nên đã chuyển cho kỹ thuật viên IT. "
    "Số ticket của bạn là {ticket_number}. Kỹ thuật viên sẽ liên hệ lại với bạn."
)
HANDOFF_WITHOUT_TICKET = (
    "Mình chưa xử lý trọn vẹn được yêu cầu này. Bạn vui lòng liên hệ trực tiếp bộ phận IT "
    "để được hỗ trợ."
)


def handoff_text(ticket_number: str | None) -> str:
    if ticket_number is None:
        return HANDOFF_WITHOUT_TICKET
    return HANDOFF_WITH_TICKET.format(ticket_number=ticket_number)


def make_handoff_node(
    deps: AgentDeps,
):
    def handoff(state: AgentState, runtime: Runtime[GraphContext]) -> dict[str, Any]:
        rc, turn = runtime.context.rc, runtime.context.turn
        with rc.session_factory() as session:
            closing = close_open_tool_calls(
                session,
                rc.clock,
                deps.core,
                turn.token,
                state["conversation_id"],
                state["messages"],
                BUDGET_EXCEEDED,
            )
            session.commit()
        number = deps.core.escalate(turn.token, BUDGET_EXCEEDED)
        return {"messages": [*closing, AIMessage(handoff_text(number))], "pending_ui": None}

    return handoff
