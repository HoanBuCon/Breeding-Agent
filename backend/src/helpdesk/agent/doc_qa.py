"""Answering a question from the internal documents: the ``doc_qa`` subgraph (ADR-011, ADR-016).

``retrieve`` (one branch per idea, each with its own database session) then ``generate`` (the
LLM, structured output) then ``verify`` (deterministic BR-20 check: every citation must be a
passage retrieved in this run; one correction round, then the bad citations are dropped and the
answer is flagged). With nothing retrieved the model is not called at all.

The graph is compiled without a checkpointer so passage text never reaches the checkpoint table
(ADR-016), and it is always invoked with a fresh config and an explicit recursion limit, because
a nested run would otherwise inherit the caller's limit (ADR-017 item 10). Every model call goes
through the ``ChatProvider`` handed in, which the caller wraps for metering.
"""

import operator
import re
import warnings
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Annotated, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Send
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from helpdesk.agent.llm.provider import ChatMessage, ChatOptions, ChatProvider
from helpdesk.agent.spotlight import strip_markers, wrap_untrusted
from helpdesk.core.config import DocQaModeName
from helpdesk.core.run_context import RunContext
from helpdesk.policy.context import ActionContext
from helpdesk.services.knowledge.acl import allowed_document_ids
from helpdesk.services.knowledge.search import RetrievalMode, SearchHit, embed_query, search

# The explicit durability in ``DocQa.answer`` is deliberate, see the comment there.
warnings.filterwarnings("ignore", message="`durability` has no effect when no checkpointer")

DocQaStatus = Literal["answered", "partial", "not_found"]
Purpose = Literal["troubleshooting", "policy"]

RECURSION_LIMIT = 25
DEFAULT_TOP_K = 5
MAX_GENERATE_ATTEMPTS = 2
QUOTE_MAX_CHARS = 200

NOT_FOUND_ANSWER = "Tôi không tìm thấy thông tin này trong các tài liệu bạn được phép xem."
UNREADABLE_ANSWER = "Không tạo được câu trả lời đáng tin cậy từ tài liệu. Vui lòng thử lại."
UNVERIFIED_WARNING = "(Chưa xác minh được nguồn trích dẫn của câu trả lời này.)"

_PROMPT_PATH = Path(__file__).parent / "prompts" / "doc_qa_generate.v1.md"
_INLINE_CITATION = re.compile(r"\[([A-Z]{2,4}-\d{3}#\d+)\]")
_WHITESPACE = re.compile(r"\s+")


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


class _Draft(BaseModel):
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


class _RetrieveInput(TypedDict):
    ctx: ActionContext
    query: str


class _State(TypedDict):
    ctx: ActionContext
    question: str
    purpose: Purpose
    hits: Annotated[list[SearchHit], operator.add]
    retrieval_modes: Annotated[list[str], operator.add]
    prompt_tokens: Annotated[int, operator.add]
    attempts: int
    draft: _Draft | None
    draft_error: str | None
    problems: list[str]
    answer: DocQaAnswer | None


@cache
def _system_prompt() -> str:
    return _PROMPT_PATH.read_text(encoding="utf-8")


@dataclass(frozen=True, slots=True)
class DocQaOptions:
    top_k: int = DEFAULT_TOP_K
    retrieval_mode: RetrievalMode | None = None  # None: the RETRIEVAL_MODE setting
    mode: DocQaModeName | None = None  # None: the DOC_QA_MODE setting


class DocQa:
    def __init__(
        self,
        provider: ChatProvider,
        run_context: RunContext,
        options: DocQaOptions | None = None,
    ) -> None:
        self._provider = provider
        self._run_context = run_context
        self._options = options or DocQaOptions()
        self._graph = self._build_graph()

    def answer(self, ctx: ActionContext, question: str, purpose: Purpose) -> DocQaAnswer:
        """``ctx`` decides what may be read (BR-19); the model never sees or chooses it."""
        state = self._graph.invoke(
            {
                "ctx": ctx,
                "question": question,
                "purpose": purpose,
                "hits": [],
                "retrieval_modes": [],
                "prompt_tokens": 0,
                "attempts": 0,
                "draft": None,
                "draft_error": None,
                "problems": [],
                "answer": None,
            },
            {"recursion_limit": RECURSION_LIMIT},
            context=self._run_context,
            durability="exit",  # else "sync" is inherited and fails without a checkpointer
        )
        answer = state["answer"]
        if answer is None:
            raise RuntimeError("doc_qa finished without an answer")
        return answer

    def _build_graph(self):
        builder = StateGraph(_State, context_schema=RunContext)
        builder.add_node("retrieve", self._retrieve, input_schema=_RetrieveInput)
        builder.add_node("not_found", self._not_found)
        builder.add_node("generate", self._generate)
        builder.add_node("verify", self._verify)
        builder.add_node("finalize", self._finalize)
        builder.add_conditional_edges(START, self._fan_out, ["retrieve"])
        builder.add_conditional_edges("retrieve", self._after_retrieve, ["generate", "not_found"])
        builder.add_edge("generate", "verify")
        builder.add_conditional_edges("verify", self._after_verify, ["generate", "finalize"])
        builder.add_edge("not_found", END)
        builder.add_edge("finalize", END)
        return builder.compile(checkpointer=False)

    def _fan_out(self, state: _State) -> list[Send]:
        ideas = [state["question"]]
        return [Send("retrieve", _RetrieveInput(ctx=state["ctx"], query=idea)) for idea in ideas]

    def _retrieve(self, state: _RetrieveInput, runtime: Runtime[RunContext]) -> dict[str, object]:
        settings = runtime.context.settings
        mode = self._options.retrieval_mode or settings.retrieval_mode
        models = runtime.context.retrieval_models
        # Before the transaction, so a slow model does not hold a database connection
        query_vector = embed_query(mode, state["query"], models)
        with runtime.context.session_factory() as session, session.begin():
            allowed = allowed_document_ids(session, state["ctx"])
            result = search(
                session,
                state["ctx"],
                state["query"],
                allowed_ids=allowed,
                top_k=self._options.top_k,
                mode=mode,
                models=models,
                query_vector=query_vector,
            )
        return {"hits": result.hits, "retrieval_modes": [result.mode]}

    @staticmethod
    def _after_retrieve(state: _State) -> Literal["generate", "not_found"]:
        return "generate" if state["hits"] else "not_found"

    @staticmethod
    def _not_found(state: _State) -> dict[str, DocQaAnswer]:
        answer = DocQaAnswer(
            "not_found", NOT_FOUND_ANSWER, (), (), {}, 0, retrieval_mode=_mode_used(state)
        )
        return {"answer": answer}

    def _generate(self, state: _State) -> dict[str, object]:
        messages = [
            ChatMessage("system", _system_prompt()),
            ChatMessage("user", _user_message(state)),
        ]
        result = self._provider.complete(messages, options=ChatOptions(json_output=True))
        draft, error = _parse_draft(result.message.content)
        return {
            "draft": draft,
            "draft_error": error,
            "attempts": state["attempts"] + 1,
            "prompt_tokens": result.usage.prompt_tokens,
        }

    @staticmethod
    def _verify(state: _State) -> dict[str, list[str]]:
        draft = state["draft"]
        if draft is None:
            return {"problems": [state["draft_error"] or "the reply was not usable"]}
        return {"problems": _citation_problems(draft, _retrieved_refs(state))}

    @staticmethod
    def _after_verify(state: _State) -> Literal["generate", "finalize"]:
        if state["problems"] and state["attempts"] < MAX_GENERATE_ATTEMPTS:
            return "generate"
        return "finalize"

    @staticmethod
    def _finalize(state: _State) -> dict[str, DocQaAnswer]:
        refs = _retrieved_refs(state)
        scores = {hit.ref: hit.score for hit in state["hits"]}
        tokens = state["prompt_tokens"]
        trace = {
            "retrieval_mode": _mode_used(state),
            "stage_scores": _stage_scores(state["hits"]),
        }
        draft = state["draft"]
        if draft is None:
            unreadable = DocQaAnswer(
                "not_found", UNREADABLE_ANSWER, (), refs, scores, tokens, **trace
            )
            return {"answer": unreadable}
        if draft.status == "not_found":
            answer = DocQaAnswer("not_found", draft.answer, (), refs, scores, tokens, **trace)
            return {"answer": answer}
        by_ref = {hit.ref: hit for hit in state["hits"]}
        valid = [ref for ref in draft.cited_refs if ref in by_ref]
        text = _INLINE_CITATION.sub(
            lambda m: m.group(0) if m.group(1) in by_ref else "", draft.answer
        )
        warned = bool(state["problems"])
        if warned:
            text = f"{text.strip()}\n\n{UNVERIFIED_WARNING}"
        return {
            "answer": DocQaAnswer(
                draft.status,
                text,
                tuple(_citation(by_ref[ref]) for ref in valid),
                refs,
                scores,
                tokens,
                missing=tuple(draft.missing),
                citation_warning=warned,
                **trace,
            )
        }


def _mode_used(state: _State) -> str | None:
    """The mode of the run's searches; several searches that disagree are all listed."""
    modes = sorted(set(state["retrieval_modes"]))
    return ",".join(modes) if modes else None


def _stage_scores(hits: list[SearchHit]) -> dict[str, dict[str, float]]:
    stages = ("bm25", "dense", "rrf", "rerank")
    return {
        hit.ref: {name: value for name in stages if (value := getattr(hit, name)) is not None}
        for hit in hits
    }


def _retrieved_refs(state: _State) -> tuple[str, ...]:
    return tuple(hit.ref for hit in state["hits"])


def _citation_problems(draft: _Draft, retrieved: tuple[str, ...]) -> list[str]:
    if draft.status == "not_found":
        return []
    cited = draft.cited_refs
    invalid = [ref for ref in cited if ref not in retrieved]
    problems = [f"citation {ref} is not one of the provided passages" for ref in invalid]
    if not cited:
        problems.append("the answer cites no passage")
    return problems


def _parse_draft(content: str) -> tuple[_Draft | None, str | None]:
    try:
        return _Draft.model_validate_json(content), None
    except ValidationError as error:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
        return None, f"the reply is not the required JSON object ({problems})"


def _citation(hit: SearchHit) -> Citation:
    return Citation(hit.ref, hit.title, hit.heading, _quote(hit.text))


def _quote(text: str) -> str:
    flat = _WHITESPACE.sub(" ", text).strip()
    if len(flat) <= QUOTE_MAX_CHARS:
        return flat
    return flat[:QUOTE_MAX_CHARS].rsplit(" ", 1)[0] + "..."


def _passage_block(hit: SearchHit) -> str:
    body = f"Mã đoạn: {hit.ref}\nTài liệu: {hit.title}\nMục: {hit.heading}\n\n{hit.text}"
    return wrap_untrusted(hit.ref, body)


def _user_message(state: _State) -> str:
    sources = "\n\n".join(_passage_block(hit) for hit in state["hits"])
    parts = [
        f"Mục đích: {state['purpose']}",
        f"Câu hỏi: {strip_markers(state['question'])}",
        sources,
    ]
    if state["problems"]:
        listed = "\n".join(f"- {problem}" for problem in state["problems"])
        parts.append(f"Bản trả lời trước bị hệ thống kiểm tra từ chối vì:\n{listed}\nHãy sửa.")
    return "\n\n".join(parts)
