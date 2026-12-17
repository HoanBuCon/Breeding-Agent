"""The summary a technician reads when a conversation is handed over."""

import pytest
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


@pytest.mark.parametrize("reason", ALL_REASONS)
def test_every_reason_is_written_in_words_and_not_as_a_code(reason: str) -> None:
    summary = summarize_for_handoff([HumanMessage("Máy in hỏng")], reason)

    assert reason not in summary
    assert summary.startswith("Chuyển người do: ")
    assert "«Máy in hỏng»" in summary


def test_the_user_request_reads_as_a_request_for_a_technician() -> None:
    summary = summarize_for_handoff([HumanMessage("x")], handoff.REASON_USER_REQUESTED)

    assert "người dùng yêu cầu gặp nhân viên IT" in summary


def test_the_reasons_are_all_different() -> None:
    texts = {summarize_for_handoff([], reason) for reason in ALL_REASONS}

    assert len(texts) == len(ALL_REASONS)


def test_an_unknown_reason_is_still_shown_rather_than_lost() -> None:
    assert "mot_ly_do_moi" in summarize_for_handoff([], "mot_ly_do_moi")
