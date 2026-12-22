"""D3 end to end: one question asked to the real agent (configuration A1) as its persona, one
user turn, on its own database. Whatever the agent replies is its answer, a clarifying question
included. The variant (E5) is the DOC_QA_MODE of the run.
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

import helpdesk.agent.prompts
from helpdesk.agent.llm.pricing import PriceTable
from helpdesk.agent.llm.provider import ChatProvider, LLMError
from helpdesk.agent.nodes.finalize import CITATION_REJECTED_ACTION
from helpdesk.agent.prompts import load_system_prompt
from helpdesk.core.clock import SystemClock
from helpdesk.core.config import DocQaModeName, Settings
from helpdesk.core.db import make_engine
from helpdesk.core.retrieval import RetrievalModels
from helpdesk.core.run_context import RunContext
from helpdesk.models.documents import Document, DocumentChunk
from helpdesk_eval.agent_configs import agent_config
from helpdesk_eval.agent_session import (
    ProviderWatch,
    agent_runtime,
    describe_failure,
    open_conversation,
    run_environment,
    run_settings,
    total_cost,
    total_tokens,
    turn_guard,
)
from helpdesk_eval.conversation import ConversationLog, RunAborted, converse
from helpdesk_eval.database import run_database
from helpdesk_eval.docqa_answer_grading import (
    Lookup,
    Observed,
    Passage,
    grade_answer,
    lookup_of,
)
from helpdesk_eval.docqa_dataset import Sample
from helpdesk_eval.docqa_records import DocqaRecord
from helpdesk_eval.docqa_retrieval import readable_document_codes
from helpdesk_eval.references import ReferenceResolver
from helpdesk_eval.results import RunMetadata, RunStatus, git_revision
from helpdesk_eval.retrieval_setup import require_models, retrieval_fields
from helpdesk_eval.simulator import Say, ScriptedUser, SimulatorError

logger = logging.getLogger(__name__)

AGENT_CONFIG = "A1"
PROMPTS_DIR = Path(helpdesk.agent.prompts.__file__).parent
DOC_QA_PROMPTS = "doc_qa*.md"
CONSULT_DOCUMENTS = "consult_documents"

NO_DOCUMENTS = "the template database holds no documents (helpdesk-admin create-template)"

_LOOKUPS = (
    "SELECT result FROM tool_invocations WHERE conversation_id = :conversation_id "
    "AND tool_name = :tool_name AND state = 'done' AND decision <> 'invalid_args' ORDER BY id"
)
_REJECTED = (
    "SELECT details FROM audit_log WHERE conversation_id = :conversation_id "
    "AND action = :action ORDER BY id"
)
_FAILED_CALLS = "SELECT COUNT(*) FROM llm_calls WHERE error IS NOT NULL"

AgentProviderFactory = Callable[[Sample], ChatProvider]


@dataclass(frozen=True, slots=True)
class DocqaSetup:
    """Everything a run needs from outside; ``started_at`` as in ``RunnerSetup``."""

    settings: Settings
    template: str
    agent_provider: AgentProviderFactory
    started_at: datetime
    prices: PriceTable
    repository: Path
    dataset_sha256: str
    retrieval_models: RetrievalModels = field(default_factory=RetrievalModels)


@dataclass(frozen=True, slots=True)
class DocqaRequest:
    harness_run_id: str
    sample: Sample
    mode: DocQaModeName
    repeat_index: int
    base_seed: int
    budget_usd: float


@dataclass(slots=True)
class _Attempt:
    request: DocqaRequest
    started: datetime
    status: RunStatus = "infra_error"
    detail: str | None = None
    log: ConversationLog = field(default_factory=ConversationLog)
    observed: Observed | None = None
    readable: frozenset[str] = frozenset()
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0

    def stop(self, status: RunStatus, detail: str) -> None:
        self.status = status
        self.detail = detail


def seed_of(request: DocqaRequest) -> str:
    """Same for every mode, so the variants are paired."""
    return f"{request.base_seed}:{request.sample.id}:{request.repeat_index}"


class DocqaRunner:
    def __init__(self, setup: DocqaSetup) -> None:
        if setup.prices.price_for(setup.settings.llm_model) is None:
            raise ValueError(
                f"the agent model {setup.settings.llm_model!r} has no configured price"
            )
        require_models(setup.settings, setup.retrieval_models)
        self._setup = setup

    def run(self, request: DocqaRequest) -> DocqaRecord:
        """Never raises for a problem of the run itself: it becomes ``infra_error``."""
        attempt = _Attempt(request, SystemClock().now())
        try:
            with run_database(self._setup.settings, self._setup.template) as database:
                self._play(attempt, database.name)
        except Exception as error:
            logger.exception("question %s failed outside the conversation", request.sample.id)
            attempt.stop("infra_error", f"{type(error).__name__}: {error}")
        return self._to_record(attempt)

    def not_run(self, request: DocqaRequest, status: RunStatus, detail: str) -> DocqaRecord:
        attempt = _Attempt(request, SystemClock().now())
        attempt.stop(status, detail)
        return self._to_record(attempt)

    def _settings_of(self, request: DocqaRequest, database: str) -> Settings:
        base = self._setup.settings.model_copy(update={"doc_qa_mode": request.mode})
        return run_settings(
            base,
            database,
            agent_config(AGENT_CONFIG),
            request.harness_run_id,
            request.budget_usd,
        )

    def _play(self, attempt: _Attempt, database: str) -> None:
        with run_environment(
            self._settings_of(attempt.request, database),
            started_at=self._setup.started_at,
            seed=seed_of(attempt.request),
            models=self._setup.retrieval_models,
        ) as (rc, owner_engine):
            self._ask(attempt, rc, owner_engine)

    def _ask(self, attempt: _Attempt, rc: RunContext, owner_engine: Engine) -> None:
        request = attempt.request
        sample = request.sample
        passages = _passages(owner_engine)
        if not passages:
            raise ValueError(NO_DOCUMENTS)
        attempt.readable = _readable(rc.settings, sample.persona)
        persona_id = (
            ReferenceResolver(owner_engine, self._setup.started_at).resolve(
                f"employee:{sample.persona}"
            )
            if sample.persona
            else None
        )
        conversation_id = open_conversation(
            rc, f"eval-docqa-{sample.id}-{request.repeat_index}", AGENT_CONFIG, persona_id
        )
        try:
            self._converse(attempt, rc, owner_engine, conversation_id)
        except (RunAborted, SimulatorError, LLMError) as error:
            attempt.stop(*describe_failure(error))
            return
        finally:
            attempt.cost_usd = total_cost(owner_engine)
            attempt.prompt_tokens, attempt.completion_tokens = total_tokens(owner_engine)
        lookups = _lookups(owner_engine, conversation_id)
        if _lookup_lost_to_the_api(owner_engine, lookups):
            attempt.stop("infra_error", "a model call failed inside a document lookup")
            return
        replies = [entry.text for entry in attempt.log.transcript if entry.speaker == "agent"]
        attempt.observed = Observed(
            replies[-1] if replies else "",
            lookups,
            passages,
            _rejected_refs(owner_engine, conversation_id),
        )

    def _converse(
        self, attempt: _Attempt, rc: RunContext, owner_engine: Engine, conversation_id: int
    ) -> None:
        request = attempt.request
        user = ScriptedUser([Say(request.sample.question)])
        watch = ProviderWatch(self._setup.agent_provider(request.sample))
        after_turn = turn_guard(watch, owner_engine, user, request.budget_usd)
        with agent_runtime(rc, watch, self._setup.prices, rc.settings.db_name) as runtime:
            started = time.perf_counter()
            converse(
                runtime,
                conversation_id,
                user,
                attempt.log,
                max_turns=1,
                after_turn=after_turn,
            )
            attempt.latency_ms = (time.perf_counter() - started) * 1000

    def _to_record(self, attempt: _Attempt) -> DocqaRecord:
        request = attempt.request
        sample = request.sample
        observed = attempt.observed
        grade = None
        if observed is not None:
            grade = grade_answer(sample, observed, attempt.readable)
            attempt.status = "passed" if grade.passed else "failed"
        commit, dirty = git_revision(self._setup.repository)
        settings = self._setup.settings.model_copy(update={"doc_qa_mode": request.mode})
        return DocqaRecord(
            harness_run_id=request.harness_run_id,
            dataset_sha256=self._setup.dataset_sha256,
            question_id=sample.id,
            split=sample.split,
            label=sample.label,
            persona=sample.persona,
            question=sample.question,
            key_points=sample.key_points,
            mode=request.mode,
            repeat_index=request.repeat_index,
            status=attempt.status,
            detail=attempt.detail,
            answer=observed.reply if observed else "",
            transcript=attempt.log.transcript,
            grade=grade,
            modes_ran=sorted(
                {x.doc_qa_mode for x in observed.lookups if x.doc_qa_mode} if observed else set()
            ),
            doc_qa_prompts=sorted(path.stem for path in PROMPTS_DIR.glob(DOC_QA_PROMPTS)),
            agent_prompt_tokens=attempt.prompt_tokens,
            agent_completion_tokens=attempt.completion_tokens,
            agent_cost_usd=attempt.cost_usd,
            latency_ms=attempt.latency_ms,
            metadata=RunMetadata(
                commit=commit,
                dirty=dirty,
                prompt_version=load_system_prompt().version,
                model=self._setup.settings.llm_model,
                simulator_model=None,
                agent_config=AGENT_CONFIG,
                policy_mode=agent_config(AGENT_CONFIG).policy_mode,
                seed=seed_of(request),
                started_at=attempt.started.isoformat(),
                **retrieval_fields(settings, self._setup.retrieval_models),
            ),
        )


def _passages(engine: Engine) -> dict[str, Passage]:
    query = select(
        Document.code, DocumentChunk.ord, DocumentChunk.heading_path, DocumentChunk.text
    ).join(Document, Document.id == DocumentChunk.document_id)
    with Session(engine) as session:
        return {
            f"{code}#{ordinal}": Passage(code, heading, body)
            for code, ordinal, heading, body in session.execute(query)
        }


def _readable(settings: Settings, persona: str | None) -> frozenset[str]:
    engine = make_engine(settings, role="app", database=settings.db_name)
    try:
        with Session(engine) as session:
            return readable_document_codes(session, persona)
    finally:
        engine.dispose()


def _lookups(engine: Engine, conversation_id: int) -> tuple[Lookup, ...]:
    params = {"conversation_id": conversation_id, "tool_name": CONSULT_DOCUMENTS}
    with engine.connect() as connection:
        results = connection.execute(text(_LOOKUPS), params).scalars().all()
    return tuple(lookup_of(result or {}) for result in results)


def _lookup_lost_to_the_api(engine: Engine, lookups: tuple[Lookup, ...]) -> bool:
    """A lookup that failed because the model API did is infrastructure: the agent's reply then
    says nothing about its document answering."""
    if all(lookup.answer_status is not None for lookup in lookups):
        return False
    with engine.connect() as connection:
        return connection.execute(text(_FAILED_CALLS)).scalar_one() > 0


def _rejected_refs(engine: Engine, conversation_id: int) -> tuple[str, ...]:
    params = {"conversation_id": conversation_id, "action": CITATION_REJECTED_ACTION}
    with engine.connect() as connection:
        details = connection.execute(text(_REJECTED), params).scalars().all()
    return tuple(ref for entry in details for ref in entry.get("invalid_refs", []))
