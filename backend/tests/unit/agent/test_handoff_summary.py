"""The summary a technician reads when a conversation is handed over."""

from langchain_core.messages import HumanMessage

from helpdesk.agent.nodes import handoff
from helpdesk.agent.nodes.handoff import summarize_for_handoff

ALL_REASONS = [
    handoff.REASON_LLM_ERROR,
    handoff.REASON_LLM_BUDGET,
    handoff.REASON_RECURSION,
    handoff.REASON_INTERRUPTED,
    handoff.REASON_USER_REQUESTED,
    handoff.BUDGET_EXCEEDED,
]


def test_every_reason_is_written_in_words_and_not_as_a_code() -> None:
    for reason in ALL_REASONS:
        summary = summarize_for_handoff([HumanMessage("Máy in hỏng")], reason)
        assert reason not in summary
        assert summary.startswith("Chuyển người do: ")
        assert "«Máy in hỏng»" in summary
    assert "mot_ly_do_moi" in summarize_for_handoff([], "mot_ly_do_moi")
