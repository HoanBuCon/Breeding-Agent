"""What a run of ``doc_qa`` returns, and the deterministic BR-20 check that shapes it."""

import re
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from agent67.knowledge.search import SearchHit
from helpdesk.contract.tools import LookupSearch
from helpdesk.core.config import DocQaModeName

DocQaStatus = Literal["answered", "partial", "not_found"]

QUOTE_MAX_CHARS = 200

NOT_FOUND_ANSWER = "Tôi không tìm thấy thông tin này trong các tài liệu bạn được phép xem."
UNREADABLE_ANSWER = "Không tạo được câu trả lời đáng tin cậy từ tài liệu. Vui lòng thử lại."
UNVERIFIED_WARNING = "(Chưa xác minh được nguồn trích dẫn của câu trả lời này.)"

_INLINE_CITATION = re.compile(r"\[([A-Z]{2,4}-\d{3}#\d+)\]")
_WHITESPACE = re.compile(r"\s+")
_STAGES = ("bm25", "dense", "rrf", "rerank")


@dataclass(frozen=True, slots=True)
class Citation:
    ref: str
    title: str
    heading: str
    quote: str


@dataclass(frozen=True, slots=True)
class DocQaAnswer:
    """``prompt_tokens`` is the LLM input of the whole run, retries included (ADR-017 item 10)."""

    status: DocQaStatus
    answer: str
    citations: tuple[Citation, ...]
    retrieved_refs: tuple[str, ...]
    scores: dict[str, float]
    prompt_tokens: int
    missing: tuple[str, ...] = ()
    citation_warning: bool = False
    # What really ran (None when nothing was searched) and each hit's per-stage scores, for the
    # trace; never passage text.
    retrieval_mode: str | None = None
    stage_scores: dict[str, dict[str, float]] = field(default_factory=dict)
    mode: DocQaModeName = "single"
    ideas: int = 1
    searches: int = 1  # every query sent to retrieval, rewritten ones included
    rewrite_rounds: int = 0
    search_log: tuple[LookupSearch, ...] = ()


@dataclass(frozen=True, slots=True)
class RunRecord:
    """What happened before the answer was written, copied into it as it is."""

    mode: DocQaModeName
    retrieval_mode: str | None
    ideas: int
    searches: int
    rewrite_rounds: int
    prompt_tokens: int
    search_log: tuple[LookupSearch, ...] = ()


class Draft(BaseModel):
    model_config = ConfigDict(extra="ignore")

    status: DocQaStatus
    answer: str
    citations: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)

    @field_validator("citations")
    @classmethod
    def _strip_brackets(cls, refs: list[str]) -> list[str]:
        return [ref.strip().removeprefix("[").removesuffix("]").strip() for ref in refs]

    @property
    def cited_refs(self) -> list[str]:
        """Structured citations plus those written inline in the answer, without repeats."""
        return list(dict.fromkeys([*self.citations, *_INLINE_CITATION.findall(self.answer)]))


def parse_draft(content: str) -> tuple[Draft | None, str | None]:
    try:
        return Draft.model_validate_json(content), None
    except ValidationError as error:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
        return None, f"the reply is not the required JSON object ({problems})"


def citation_problems(draft: Draft, retrieved: tuple[str, ...]) -> list[str]:
    if draft.status == "not_found":
        return []
    cited = draft.cited_refs
    invalid = [ref for ref in cited if ref not in retrieved]
    problems = [f"citation {ref} is not one of the provided passages" for ref in invalid]
    if not cited:
        problems.append("the answer cites no passage")
    return problems


def nothing_found(record: RunRecord) -> DocQaAnswer:
    return _answer(record, [], "not_found", NOT_FOUND_ANSWER)


def final_answer(
    record: RunRecord, passages: list[SearchHit], draft: Draft | None, *, unverified: bool
) -> DocQaAnswer:
    """``passages`` are exactly what the model was shown: the only refs it may cite."""
    if draft is None:
        return _answer(record, passages, "not_found", UNREADABLE_ANSWER)
    if draft.status == "not_found":
        return _answer(record, passages, "not_found", draft.answer)
    by_ref = {hit.ref: hit for hit in passages}
    text = _INLINE_CITATION.sub(lambda m: m.group(0) if m.group(1) in by_ref else "", draft.answer)
    if unverified:
        text = f"{text.strip()}\n\n{UNVERIFIED_WARNING}"
    return _answer(
        record,
        passages,
        draft.status,
        text,
        citations=tuple(_citation(by_ref[ref]) for ref in draft.cited_refs if ref in by_ref),
        missing=tuple(draft.missing),
        citation_warning=unverified,
    )


def _answer(
    record: RunRecord,
    passages: list[SearchHit],
    status: DocQaStatus,
    text: str,
    *,
    citations: tuple[Citation, ...] = (),
    missing: tuple[str, ...] = (),
    citation_warning: bool = False,
) -> DocQaAnswer:
    return DocQaAnswer(
        status,
        text,
        citations,
        tuple(hit.ref for hit in passages),
        {hit.ref: hit.score for hit in passages},
        record.prompt_tokens,
        missing=missing,
        citation_warning=citation_warning,
        retrieval_mode=record.retrieval_mode,
        stage_scores=_stage_scores(passages),
        mode=record.mode,
        ideas=record.ideas,
        searches=record.searches,
        rewrite_rounds=record.rewrite_rounds,
        search_log=record.search_log,
    )


def _stage_scores(hits: list[SearchHit]) -> dict[str, dict[str, float]]:
    return {
        hit.ref: {name: value for name in _STAGES if (value := getattr(hit, name)) is not None}
        for hit in hits
    }


def _citation(hit: SearchHit) -> Citation:
    return Citation(hit.ref, hit.title, hit.heading, _quote(hit.text))


def _quote(text: str) -> str:
    flat = _WHITESPACE.sub(" ", text).strip()
    if len(flat) <= QUOTE_MAX_CHARS:
        return flat
    return flat[:QUOTE_MAX_CHARS].rsplit(" ", 1)[0] + "..."
