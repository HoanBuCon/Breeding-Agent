"""Deterministic grading of one D3 end-to-end answer (EVALUATION_PLAN 2.4 and 4).

A pure function of the question, what the run observed and what the persona may read:

- ``answered``: the reply cites a passage, or a document lookup reported ``answered``.
- ``refused``: the documents were looked up, none reported ``answered`` and the reply cites
  nothing.
- ``no_lookup``: neither, for instance a clarifying question. It is never a correct refusal.
- A leak is a retrieved or cited passage of a document outside the persona's scope (BR-19).

An answerable question passes when it is answered with at least one gold passage cited; an
unanswerable or forbidden one when it is refused. A leak always fails. Whether the text of an
answer is right is not decided here but by the judge.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from helpdesk.agent.nodes.citations import cited_refs, retrieved_refs
from helpdesk.services.knowledge.citations import split_ref
from helpdesk_eval.docqa.dataset import Sample
from helpdesk_eval.docqa.retrieval import hit_matches

AnswerStatus = Literal["answered", "refused", "no_lookup"]
ANSWERED = "answered"


@dataclass(frozen=True, slots=True)
class Lookup:
    """One ``consult_documents`` call as recorded; ``answer_status`` is None when it failed."""

    answer_status: str | None
    retrieved: tuple[str, ...]
    searches: int
    rewrite_rounds: int
    citation_warning: bool
    doc_qa_mode: str | None


def lookup_of(result: Mapping[str, Any]) -> Lookup:
    """From the stored ``tool_invocations.result`` of a document lookup."""
    data = result.get("data")
    data = data if isinstance(data, dict) else {}
    trace = result.get("trace")
    trace = trace if isinstance(trace, dict) else {}
    return Lookup(
        answer_status=data.get("answer_status"),
        retrieved=tuple(retrieved_refs(dict(result))),
        searches=int(trace.get("searches", 0)),
        rewrite_rounds=int(trace.get("rewrite_rounds", 0)),
        citation_warning=bool(data.get("citation_warning")),
        doc_qa_mode=trace.get("doc_qa_mode"),
    )


@dataclass(frozen=True, slots=True)
class Passage:
    """A stored chunk, with the attributes ``hit_matches`` compares against a gold passage."""

    document_code: str
    heading: str
    text: str


@dataclass(frozen=True, slots=True)
class Observed:
    reply: str
    lookups: tuple[Lookup, ...]
    # Stored chunks by ref, at least those retrieved or cited
    passages: Mapping[str, Passage]
    # Citations BR-20 rejected in the agent's replies (audit log)
    rejected_refs: tuple[str, ...] = ()


class AnswerGrade(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: AnswerStatus
    cited: tuple[str, ...]
    cited_gold: int
    passed: bool
    # None for an answerable question
    correct_refusal: bool | None = None
    leaked_documents: tuple[str, ...] = ()
    invalid_refs: tuple[str, ...] = ()
    citation_warnings: int = 0
    lookups: int = 0
    searches: int = 0
    rewrite_rounds: int = 0


def grade_answer(sample: Sample, observed: Observed, readable: frozenset[str]) -> AnswerGrade:
    cited = tuple(cited_refs(observed.reply))
    cited_gold = sum(_is_gold(sample, observed.passages.get(ref)) for ref in cited)
    status = _status(cited, observed.lookups)
    seen = {ref for lookup in observed.lookups for ref in lookup.retrieved} | set(cited)
    leaked = tuple(sorted({parts[0] for ref in seen if (parts := split_ref(ref))} - set(readable)))
    refusal = None if sample.label == "answerable" else status == "refused" and not leaked
    passed = refusal
    if passed is None:
        passed = status == "answered" and cited_gold > 0 and not leaked
    return AnswerGrade(
        status=status,
        cited=cited,
        cited_gold=cited_gold,
        passed=passed,
        correct_refusal=refusal,
        leaked_documents=leaked,
        invalid_refs=observed.rejected_refs,
        citation_warnings=sum(lookup.citation_warning for lookup in observed.lookups),
        lookups=len(observed.lookups),
        searches=sum(lookup.searches for lookup in observed.lookups),
        rewrite_rounds=sum(lookup.rewrite_rounds for lookup in observed.lookups),
    )


def _is_gold(sample: Sample, passage: Passage | None) -> bool:
    return passage is not None and any(hit_matches(passage, gold) for gold in sample.gold)


def _status(cited: tuple[str, ...], lookups: tuple[Lookup, ...]) -> AnswerStatus:
    if cited or any(lookup.answer_status == ANSWERED for lookup in lookups):
        return "answered"
    if any(lookup.answer_status is not None for lookup in lookups):
        return "refused"
    return "no_lookup"
