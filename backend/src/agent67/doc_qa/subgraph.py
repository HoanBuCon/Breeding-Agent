"""The ``doc_qa`` graph, in the three variants of experiment E5 (``DocQaModeName``).

``single``: ``retrieve`` the question, ``generate`` (the LLM, structured output), ``verify``
(deterministic BR-20 check: every citation must be a passage shown to the model; one correction
round, then the bad citations are dropped and the answer is flagged).
``single_expand``: the same with ``expand`` (whole sections) before ``generate``.
``agentic``: ``decompose`` into ideas, ``retrieve`` one branch per idea (each with its own
database session), ``grade``, ``rewrite`` the queries of ideas without evidence and search those
again, then ``expand``, ``generate``, ``verify``.
With nothing retrieved ``generate`` is not called.

The graph is compiled without a checkpointer so passage text never reaches the checkpoint table
(ADR-016), and it is always invoked with a fresh config and an explicit recursion limit, because
a nested run would otherwise inherit the caller's limit (ADR-017 item 10). Every model call goes
through the providers handed in, which the caller wraps for metering.
"""

import operator
import warnings
from dataclasses import dataclass
from typing import Annotated, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Send

from agent67.doc_qa import planning
from agent67.doc_qa.answer import (
    DocQaAnswer,
    Draft,
    RunRecord,
    citation_problems,
    final_answer,
    nothing_found,
    parse_draft,
)
from agent67.doc_qa.evidence import (
    SearchRecord,
    best_first,
    expand,
    merge,
    passages_by_idea,
    without_evidence,
)
from agent67.doc_qa.planning import Idea
from agent67.knowledge.acl import allowed_document_ids
from agent67.knowledge.search import (
    RetrievalMode,
    SearchHit,
    embed_query,
    read_section,
    search,
)
from agent67.llm.metering import BoundProvider
from agent67.llm.provider import ChatMessage, ChatOptions, ChatProvider
from agent67.prompts import load_prompt_file
from agent67.spotlight import strip_markers, wrap_untrusted
from helpdesk.contract.agent_client import DocumentScope
from helpdesk.contract.tools import LookupSearch
from helpdesk.core.config import DocQaModeName
from helpdesk.core.run_context import AgentRunContext

# The explicit durability in ``DocQa.answer`` is deliberate, see the comment there.
warnings.filterwarnings("ignore", message="`durability` has no effect when no checkpointer")

Purpose = Literal["troubleshooting", "policy"]

RECURSION_LIMIT = 25  # the longest path, two rewrite rounds and a correction, is 15 steps
DEFAULT_TOP_K = 5
MAX_GENERATE_ATTEMPTS = 2
MAX_REWRITE_ROUNDS = 2


@dataclass(frozen=True, slots=True)
class DocQaOptions:
    top_k: int = DEFAULT_TOP_K
    retrieval_mode: RetrievalMode | None = None  # None: the RETRIEVAL_MODE setting
    mode: DocQaModeName | None = None  # None: the DOC_QA_MODE setting


@dataclass(frozen=True, slots=True)
class DocQaProviders:
    """One provider per LLM step, so that each call is metered under its own purpose."""

    decompose: ChatProvider
    rewrite: ChatProvider
    generate: ChatProvider


def _tagged_for(provider: ChatProvider, conversation_id: int | None) -> ChatProvider:
    """A metered provider records its calls under the conversation the lookup is for."""
    if isinstance(provider, BoundProvider):
        return provider.for_conversation(conversation_id)
    return provider


class _RetrieveInput(TypedDict):
    scope: DocumentScope
    idea: int
    round: int
    query: str


class _State(TypedDict):
    scope: DocumentScope
    conversation_id: int | None
    question: str
    purpose: Purpose
    mode: DocQaModeName
    ideas: list[Idea]
    round: int
    new_queries: dict[int, str]  # what ``rewrite`` wants searched, by idea position
    records: Annotated[list[SearchRecord], operator.add]
    passages: list[SearchHit]  # what ``generate`` shows the model, replaced, never appended
    prompt_tokens: Annotated[int, operator.add]
    attempts: int
    draft: Draft | None
    draft_error: str | None
    problems: list[str]
    answer: DocQaAnswer | None


class DocQa:
    def __init__(
        self,
        provider: ChatProvider | DocQaProviders,
        run_context: AgentRunContext,
        options: DocQaOptions | None = None,
    ) -> None:
        """A single ``provider`` serves every step."""
        self._providers = (
            provider
            if isinstance(provider, DocQaProviders)
            else DocQaProviders(provider, provider, provider)
        )
        self._run_context = run_context
        self._options = options or DocQaOptions()
        self._graph = self._build_graph()

    def answer(
        self,
        scope: DocumentScope,
        conversation_id: int | None,
        question: str,
        purpose: Purpose,
    ) -> DocQaAnswer:
        """``scope`` decides what may be read (BR-19); the model never sees or chooses it.
        The model calls are recorded under ``conversation_id``."""
        state = self._graph.invoke(
            self._initial_state(scope, conversation_id, question, purpose),
            {"recursion_limit": RECURSION_LIMIT},
            context=self._run_context,
            durability="exit",  # else "sync" is inherited and fails without a checkpointer
        )
        answer = state["answer"]
        if answer is None:
            raise RuntimeError("doc_qa finished without an answer")
        return answer

    def _initial_state(
        self,
        scope: DocumentScope,
        conversation_id: int | None,
        question: str,
        purpose: Purpose,
    ) -> _State:
        return {
            "scope": scope,
            "conversation_id": conversation_id,
            "question": question,
            "purpose": purpose,
            "mode": self._options.mode or self._run_context.settings.doc_qa_mode,
            "ideas": [Idea(question, question)],
            "round": 0,
            "new_queries": {},
            "records": [],
            "passages": [],
            "prompt_tokens": 0,
            "attempts": 0,
            "draft": None,
            "draft_error": None,
            "problems": [],
            "answer": None,
        }

    def _build_graph(self):
        builder = StateGraph(_State, context_schema=AgentRunContext)
        builder.add_node("decompose", self._decompose)
        builder.add_node("retrieve", self._retrieve, input_schema=_RetrieveInput)
        builder.add_node("grade", self._grade)
        builder.add_node("rewrite", self._rewrite)
        builder.add_node("expand", self._expand)
        builder.add_node("not_found", self._not_found)
        builder.add_node("generate", self._generate)
        builder.add_node("verify", self._verify)
        builder.add_node("finalize", self._finalize)
        after_evidence = ["expand", "generate", "not_found"]
        builder.add_conditional_edges(START, self._start, ["decompose", "retrieve"])
        builder.add_conditional_edges("decompose", self._first_searches, ["retrieve"])
        builder.add_edge("retrieve", "grade")
        builder.add_conditional_edges("grade", self._after_grade, ["rewrite", *after_evidence])
        builder.add_conditional_edges("rewrite", self._after_rewrite, ["retrieve", *after_evidence])
        builder.add_edge("expand", "generate")
        builder.add_edge("generate", "verify")
        builder.add_conditional_edges("verify", self._after_verify, ["generate", "finalize"])
        builder.add_edge("not_found", END)
        builder.add_edge("finalize", END)
        return builder.compile(checkpointer=False)

    def _start(self, state: _State) -> Literal["decompose"] | list[Send]:
        return "decompose" if state["mode"] == "agentic" else self._first_searches(state)

    def _decompose(self, state: _State) -> dict[str, object]:
        provider = _tagged_for(self._providers.decompose, state["conversation_id"])
        ideas, tokens = planning.decompose(provider, state["question"])
        return {"ideas": ideas or state["ideas"], "prompt_tokens": tokens}

    @staticmethod
    def _first_searches(state: _State) -> list[Send]:
        return _searches(state, {i: idea.query for i, idea in enumerate(state["ideas"])})

    def _retrieve(
        self, state: _RetrieveInput, runtime: Runtime[AgentRunContext]
    ) -> dict[str, object]:
        settings = runtime.context.settings
        mode = self._options.retrieval_mode or settings.retrieval_mode
        models = runtime.context.retrieval_models
        # Before the transaction, so a slow model does not hold a database connection
        query_vector = embed_query(mode, state["query"], models)
        with runtime.context.session_factory() as session, session.begin():
            allowed = allowed_document_ids(session, state["scope"])
            result = search(
                session,
                state["scope"],
                state["query"],
                allowed_ids=allowed,
                top_k=self._options.top_k,
                mode=mode,
                models=models,
                query_vector=query_vector,
            )
        record = SearchRecord(
            state["idea"], state["round"], state["query"], result.mode, result.hits
        )
        return {"records": [record]}

    def _grade(self, state: _State) -> dict[str, list[SearchHit]]:
        return {"passages": merge(self._by_idea(state))}

    def _by_idea(self, state: _State) -> list[list[SearchHit]]:
        return passages_by_idea(state["records"], len(state["ideas"]), self._options.top_k)

    def _after_grade(self, state: _State) -> Literal["rewrite", "expand", "generate", "not_found"]:
        may_rewrite = state["mode"] == "agentic" and state["round"] < MAX_REWRITE_ROUNDS
        if may_rewrite and without_evidence(state["records"], len(state["ideas"])):
            return "rewrite"
        return _after_evidence(state)

    def _rewrite(self, state: _State) -> dict[str, object]:
        records = state["records"]  # one idea's searches are appended round by round
        missing = {
            idea: (state["ideas"][idea], [r.query for r in records if r.idea == idea])
            for idea in without_evidence(records, len(state["ideas"]))
        }
        provider = _tagged_for(self._providers.rewrite, state["conversation_id"])
        queries, tokens = planning.rewrite(provider, state["question"], missing)
        if queries is None:
            return {"new_queries": {}, "prompt_tokens": tokens}
        return {"new_queries": queries, "round": state["round"] + 1, "prompt_tokens": tokens}

    @staticmethod
    def _after_rewrite(
        state: _State,
    ) -> Literal["expand", "generate", "not_found"] | list[Send]:
        if state["new_queries"]:
            return _searches(state, state["new_queries"])
        return _after_evidence(state)

    def _expand(
        self, state: _State, runtime: Runtime[AgentRunContext]
    ) -> dict[str, list[SearchHit]]:
        with runtime.context.session_factory() as session, session.begin():
            allowed = allowed_document_ids(session, state["scope"])
            passages = expand(
                state["passages"],
                best_first(self._by_idea(state)),
                lambda hit: read_section(
                    session,
                    state["scope"],
                    allowed_ids=allowed,
                    document_code=hit.document_code,
                    heading=hit.heading,
                ),
            )
        return {"passages": passages}

    @staticmethod
    def _not_found(state: _State) -> dict[str, DocQaAnswer]:
        return {"answer": nothing_found(_run_record(state))}

    def _generate(self, state: _State) -> dict[str, object]:
        messages = [
            ChatMessage("system", load_prompt_file("doc_qa_generate.v1.md")),
            ChatMessage("user", _user_message(state)),
        ]
        provider = _tagged_for(self._providers.generate, state["conversation_id"])
        result = provider.complete(messages, options=ChatOptions(json_output=True))
        draft, error = parse_draft(result.message.content)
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
        refs = tuple(hit.ref for hit in state["passages"])
        return {"problems": citation_problems(draft, refs)}

    @staticmethod
    def _after_verify(state: _State) -> Literal["generate", "finalize"]:
        if state["problems"] and state["attempts"] < MAX_GENERATE_ATTEMPTS:
            return "generate"
        return "finalize"

    @staticmethod
    def _finalize(state: _State) -> dict[str, DocQaAnswer]:
        answer = final_answer(
            _run_record(state),
            state["passages"],
            state["draft"],
            unverified=bool(state["problems"]),
        )
        return {"answer": answer}


def _searches(state: _State, queries: dict[int, str]) -> list[Send]:
    return [
        Send(
            "retrieve",
            _RetrieveInput(scope=state["scope"], idea=idea, round=state["round"], query=query),
        )
        for idea, query in sorted(queries.items())
    ]


def _after_evidence(state: _State) -> Literal["expand", "generate", "not_found"]:
    if not state["passages"]:
        return "not_found"
    return "generate" if state["mode"] == "single" else "expand"


def _run_record(state: _State) -> RunRecord:
    # Several searches that ran in different retrieval modes are all listed
    modes = sorted({record.mode for record in state["records"]})
    return RunRecord(
        mode=state["mode"],
        retrieval_mode=",".join(modes) if modes else None,
        ideas=len(state["ideas"]),
        searches=len(state["records"]),
        rewrite_rounds=state["round"],
        prompt_tokens=state["prompt_tokens"],
        search_log=_search_log(state["records"]),
    )


def _search_log(records: list[SearchRecord]) -> tuple[LookupSearch, ...]:
    """In the order of rounds then ideas, whichever parallel branch finished first."""
    return tuple(
        LookupSearch(r.idea, r.round, r.query, r.mode, tuple(hit.ref for hit in r.hits))
        for r in sorted(records, key=lambda r: (r.round, r.idea))
    )


def _passage_block(hit: SearchHit) -> str:
    body = f"Mã đoạn: {hit.ref}\nTài liệu: {hit.title}\nMục: {hit.heading}\n\n{hit.text}"
    return wrap_untrusted(hit.ref, body)


def _user_message(state: _State) -> str:
    sources = "\n\n".join(_passage_block(hit) for hit in state["passages"])
    parts = [
        f"Mục đích: {state['purpose']}",
        f"Câu hỏi: {strip_markers(state['question'])}",
    ]
    if len(state["ideas"]) > 1:
        listed = "\n".join(f"- {strip_markers(idea.text)}" for idea in state["ideas"])
        parts.append(
            "Câu hỏi gồm các ý sau. Trả lời từng ý; ý nào các đoạn không có thông tin thì ghi "
            f"vào `missing`:\n{listed}"
        )
    parts.append(sources)
    if state["problems"]:
        listed = "\n".join(f"- {problem}" for problem in state["problems"])
        parts.append(f"Bản trả lời trước bị hệ thống kiểm tra từ chối vì:\n{listed}\nHãy sửa.")
    return "\n\n".join(parts)
