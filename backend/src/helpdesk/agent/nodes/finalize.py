"""Node ``finalize``: the last check on an answer before the user sees it (BR-20, BR-14)."""

from typing import Any

from langchain_core.messages import AIMessage, SystemMessage
from langgraph.runtime import Runtime

from helpdesk.agent.nodes.citations import UNVERIFIED_SOURCE_NOTE, invalid_refs, strip_refs
from helpdesk.agent.nodes.common import database_text
from helpdesk.agent.spotlight import system_event
from helpdesk.agent.state import MAX_INPUT_TOKENS, MAX_LLM_STEPS, AgentState
from helpdesk.core.run_context import RunContext
from helpdesk.models.enums import AuditOutcome, MessageRole
from helpdesk.services import audit
from helpdesk.services.context import build_action_context
from helpdesk.services.conversation import trace
from helpdesk.services.identity.secret_filter import redact_secrets

EMPTY_ANSWER = (
    "Xin lỗi, mình chưa có câu trả lời phù hợp. "
    "Bạn có thể nói rõ hơn hoặc nhờ kỹ thuật viên hỗ trợ."
)
CITATION_REJECTED_ACTION = "agent.citation_rejected"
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


def finalize(state: AgentState, runtime: Runtime[RunContext]) -> dict[str, Any]:
    """BR-20: every ``[CODE#n]`` must be a passage retrieved in this conversation. A wrong one
    sends the answer back to the agent once; if it stays wrong the citation is removed and a
    notice is added. Then the secret filter runs over the text (it is sent whole, never
    streamed), and the displayed copy is stored."""
    rc = runtime.context
    conversation_id = state["conversation_id"]
    answer = state["messages"][-1]
    text = _answer_text(answer)
    allowed = set(state.get("retrieved_refs", []))
    wrong = invalid_refs(text, allowed)

    if wrong and _may_retry(state):
        feedback = system_event("citation_check", _CITATION_FEEDBACK.format(refs=", ".join(wrong)))
        return {"messages": [SystemMessage(feedback)], "citation_retry": 1}

    with rc.session_factory() as session:
        if wrong:
            text = f"{strip_refs(text, set(wrong))}\n\n{UNVERIFIED_SOURCE_NOTE}"
            # Only names who the audit row is about; nothing here reads a document, so no RLS.
            ctx = build_action_context(
                session,
                conversation_id,
                channel="agent",
                policy_mode=rc.settings.policy_mode,
                request_id=f"{conversation_id}:citations",
            )
            audit.record(
                session,
                rc.clock,
                ctx,
                action=CITATION_REJECTED_ACTION,
                target_type="conversation",
                target_id=conversation_id,
                outcome=AuditOutcome.DENIED,
                details={"rule": "BR-20", "invalid_refs": wrong},
            )
        redaction = redact_secrets(
            session,
            conversation_id,
            text,
            clock=rc.clock,
            secret=rc.settings.app_secret_key.get_secret_value(),
            only_password_like=True,
        )
        shown = redaction.text.strip() or EMPTY_ANSWER
        trace.add_message(
            session,
            rc.clock,
            conversation_id,
            role=MessageRole.ASSISTANT,
            content=database_text(shown),
        )
        session.commit()
    return {"messages": [AIMessage(shown, id=answer.id)], "reply": shown}
