"""Node ``gateway``: runs the tool calls of the last assistant message."""

from typing import Any

from langchain_core.messages import AIMessage
from langgraph.runtime import Runtime

from helpdesk.agent.gateway import MAX_DOC_CALLS_PER_TURN
from helpdesk.agent.llm.convert import to_chat_message
from helpdesk.agent.llm.provider import ToolCall
from helpdesk.agent.nodes.citations import retrieved_refs
from helpdesk.agent.nodes.common import (
    DB_MESSAGE_ID,
    AgentDeps,
    emit_event,
    store_tool_message,
    tool_message,
)
from helpdesk.agent.state import MAX_WRITE_CALLS, OTP_INPUT, AgentState
from helpdesk.agent.tool_results import BatchResult
from helpdesk.core.run_context import RunContext

RETRIEVING_LABEL = "Đang tra cứu tài liệu"
CALLING_LABEL = "Đang thực hiện thao tác"
OTP_LABEL = "Cần nhập mã xác minh"


def _retrieves_documents(deps: AgentDeps, tool_name: str) -> bool:
    spec = deps.registry.get(tool_name)
    return spec is not None and spec.retrieves_documents


def _announce(deps: AgentDeps, calls: tuple[ToolCall, ...]) -> None:
    for call in calls:
        label = RETRIEVING_LABEL if _retrieves_documents(deps, call.name) else CALLING_LABEL
        emit_event({"type": "progress", "step": "tool_call", "tool": call.name, "label": label})


def _write_budget_ran_out(
    deps: AgentDeps, calls: tuple[ToolCall, ...], batch: BatchResult, writes_total: int
) -> bool:
    """A write was refused and the turn's write allowance is used up. A write dropped only
    because the batch held more than four calls is not this: the model may ask again."""
    if writes_total < MAX_WRITE_CALLS:
        return False
    for call, result in zip(calls, batch.results, strict=True):
        spec = deps.registry.get(call.name)
        refused = result.status == "skipped" and result.content["data"].get("reason") == "budget"
        if refused and spec is not None and spec.access == "write":
            return True
    return False


def make_gateway_node(
    deps: AgentDeps,
):
    def gateway(state: AgentState, runtime: Runtime[RunContext]) -> dict[str, Any]:
        rc = runtime.context
        conversation_id = state["conversation_id"]
        assistant = state["messages"][-1]
        if not isinstance(assistant, AIMessage):
            raise TypeError("gateway node expects an assistant message")
        calls = to_chat_message(assistant).tool_calls
        message_id: int = assistant.additional_kwargs[DB_MESSAGE_ID]

        _announce(deps, calls)
        batch = deps.gateway.execute_batch(
            conversation_id,
            message_id,
            calls,
            writes_left=MAX_WRITE_CALLS - state.get("write_calls", 0),
            request_id=f"{conversation_id}:{message_id}",
            doc_calls_left=MAX_DOC_CALLS_PER_TURN - state.get("doc_calls", 0),
        )
        answers = [tool_message(r.tool_call_id, r.tool_name, r.text) for r in batch.results]
        with rc.session_factory() as session:
            for answer in answers:
                store_tool_message(session, rc.clock, conversation_id, message_id, answer)
            session.commit()
        if batch.ui_action == OTP_INPUT:
            emit_event({"type": "ui_action", "action": OTP_INPUT, "label": OTP_LABEL})

        refs: list[str] = []
        for result in batch.results:
            if _retrieves_documents(deps, result.tool_name):
                refs.extend(retrieved_refs(result.content))
        writes_total = state.get("write_calls", 0) + batch.writes_used
        return {
            "messages": answers,
            "write_calls": writes_total,
            "doc_calls": state.get("doc_calls", 0) + batch.doc_calls_used,
            "tokens_in": state.get("tokens_in", 0) + batch.prompt_tokens,
            "retrieved_refs": refs,
            "pending_ui": batch.ui_action,
            "write_skipped": _write_budget_ran_out(deps, calls, batch, writes_total),
        }

    return gateway
