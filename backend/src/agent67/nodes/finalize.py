"""Node ``finalize``: the last check on an answer before the user sees it (BR-20, BR-14)."""

from typing import Any

from langchain_core.messages import AIMessage, SystemMessage
from langgraph.runtime import Runtime

from agent67 import history
from agent67.context import GraphContext
from agent67.nodes.citations import UNVERIFIED_SOURCE_NOTE, invalid_refs, strip_refs
from agent67.nodes.common import AgentDeps
from agent67.spotlight import system_event
from agent67.state import MAX_INPUT_TOKENS, MAX_LLM_STEPS, AgentState
from helpdesk.contract.enums import MessageRole
from helpdesk.core.db import database_text

EMPTY_ANSWER = (
    "Xin lỗi, mình chưa có câu trả lời phù hợp. "
    "Bạn có thể nói rõ hơn hoặc nhờ kỹ thuật viên hỗ trợ."
)
_CITATION_FEEDBACK = (
    "Các trích dẫn sau không thuộc nguồn đã truy xuất trong hội thoại này: {refs}. "
    "Hãy viết lại câu trả lời, chỉ giữ trích dẫn có thật hoặc bỏ trích dẫn đó."
)


def _may_retry(state: AgentState) -> bool:
    return (
        state.get("citation_retry", 0) == 0
        and state.get("llm_steps", 0) < MAX_LLM_STEPS
        and state.get("tokens_in", 0) < MAX_INPUT_TOKENS
    )


def _answer_text(message: Any) -> str:
    return message.content if isinstance(message.content, str) else ""


def make_finalize_node(
    deps: AgentDeps,
):
    def finalize(state: AgentState, runtime: Runtime[GraphContext]) -> dict[str, Any]:
        """BR-20: every ``[CODE#n]`` must be a passage retrieved in this conversation. A wrong
        one sends the answer back to the agent once; if it stays wrong the citation is removed
        and a notice is added. Then Core's secret filter runs over the text (it is sent whole,
        never streamed), and the displayed copy is stored."""
        rc, turn = runtime.context.rc, runtime.context.turn
        conversation_id = state["conversation_id"]
        answer = state["messages"][-1]
        text = _answer_text(answer)
        allowed = set(state.get("retrieved_refs", []))
        wrong = invalid_refs(text, allowed)

        if wrong and _may_retry(state):
            feedback = system_event(
                "citation_check", _CITATION_FEEDBACK.format(refs=", ".join(wrong))
            )
            return {"messages": [SystemMessage(feedback)], "citation_retry": 1}

        if wrong:
            text = f"{strip_refs(text, set(wrong))}\n\n{UNVERIFIED_SOURCE_NOTE}"
        shown = deps.core.release_answer(turn.token, text, wrong).strip() or EMPTY_ANSWER
        with rc.session_factory() as session:
            history.add_message(
                session,
                rc.clock,
                conversation_id,
                role=MessageRole.ASSISTANT,
                content=database_text(shown),
            )
            session.commit()
        return {"messages": [AIMessage(shown, id=answer.id)], "reply": shown}

    return finalize
