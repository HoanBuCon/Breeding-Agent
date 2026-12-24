"""One ``consult_documents`` call run for the gateway: the answer in the shape it records."""

import logging
import time

from agent67.doc_qa.answer import DocQaAnswer
from agent67.doc_qa.subgraph import DocQa
from helpdesk.contract.agent_client import Turn
from helpdesk.contract.tools import LookupOutcome
from helpdesk.core.logging import error_facts

logger = logging.getLogger(__name__)

SCORE_DIGITS = 4


def run_lookup(doc_qa: DocQa, turn: Turn, arguments: dict[str, str]) -> LookupOutcome:
    """``arguments`` are the ones the gateway validated; the scope is the one Core gave the turn.
    A failure is logged here and reported without a status, so that the gateway records it."""
    started = time.perf_counter()
    try:
        answer = doc_qa.answer(
            turn.scope,
            turn.conversation_id,
            arguments["question"],
            arguments["purpose"],  # pyright: ignore[reportArgumentType]
        )
    except Exception as exc:
        logger.error("document lookup failed", extra=error_facts(exc))
        return LookupOutcome(None, latency_ms=_elapsed_ms(started))
    return LookupOutcome(
        "not_found" if answer.status == "not_found" else "ok",
        _data(answer),
        _trace(answer),
        answer.prompt_tokens,
        _elapsed_ms(started),
        answer.search_log,
    )


def _elapsed_ms(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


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
