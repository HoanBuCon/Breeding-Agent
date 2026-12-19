"""The intake benchmark (D2) in probe mode: one sample, one configuration, its own database.

The persona opens with the sample's utterance and then answers only from its facts. The
conversation ends as soon as the agent has called record_intake, or when the user's turns run
out. The first valid record_intake call is what gets graded (EVALUATION_PLAN 2.4).
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from sqlalchemy import Engine, text

from helpdesk.agent.llm.pricing import PriceTable
from helpdesk.agent.llm.provider import ChatProvider, LLMError
from helpdesk.agent.prompts import load_system_prompt
from helpdesk.agent.tools.intake import RECORD_INTAKE
from helpdesk.core.clock import FrozenClock, SystemClock
from helpdesk.core.config import Settings
from helpdesk.core.db import make_engine
from helpdesk.core.retrieval import RetrievalModels
from helpdesk.core.rng import SeededRng
from helpdesk.core.run_context import RunContext, build_run_context
from helpdesk.models.enums import InvocationDecision
from helpdesk_eval.agent_configs import AgentConfig
from helpdesk_eval.agent_session import (
    ProviderWatch,
    agent_runtime,
    describe_failure,
    open_conversation,
    run_settings,
    total_cost,
    turn_guard,
)
from helpdesk_eval.conversation import ConversationLog, RunAborted, converse
from helpdesk_eval.database import RunDatabase, require_vectors, run_database
from helpdesk_eval.intake_dataset import Sample
from helpdesk_eval.intake_grading import (
    FieldValues,
    IntakeGrade,
    gold_fields,
    grade_intake,
    recorded_fields,
)
from helpdesk_eval.intake_results import IntakeRecord, write_intake_record
from helpdesk_eval.phone import Phone, phone_of
from helpdesk_eval.references import ReferenceResolver
from helpdesk_eval.results import RunMetadata, RunStatus, git_revision
from helpdesk_eval.retrieval_setup import require_models, retrieval_fields
from helpdesk_eval.scenario import Persona
from helpdesk_eval.simulator import (
    Finish,
    Observation,
    Say,
    SimulatedUser,
    SimulatorError,
    UserAction,
)

logger = logging.getLogger(__name__)

# Chat messages of the user, the opening one included (EVALUATION_PLAN 2.4)
MAX_USER_TURNS = 3

PERSONA_GOAL = "Nhờ IT helpdesk xử lý đúng việc bạn đã nêu ở câu mở đầu."
NO_FACTS = "Bạn không biết thêm điều gì ngoài câu mở đầu."
PERSONA_STYLE = "Văn nói, ngắn gọn như nhắn tin cho đồng nghiệp."
PERSONA_INSTRUCTIONS = (
    "Câu mở đầu bạn đã gửi là: «{utterance}». Chỉ trả lời điều trợ lý hỏi, và chỉ bằng những "
    "điều bạn biết ở trên. Nếu trợ lý hỏi điều bạn không biết thì nói bạn không biết hoặc không "
    "rõ, không đoán, không bịa. Không tự kể thêm điều trợ lý chưa hỏi."
)

_FIRST_VALID_RECORD = (
    "SELECT arguments FROM tool_invocations "
    "WHERE conversation_id = :conversation_id AND tool_name = :tool_name AND state = 'done' "
    "AND decision <> :invalid ORDER BY id LIMIT 1"
)
_AGENT_TOKENS = (
    "SELECT COALESCE(SUM(prompt_tokens), 0) AS prompt, "
    "COALESCE(SUM(completion_tokens), 0) AS completion FROM llm_calls"
)

AgentProviderFactory = Callable[[Sample], ChatProvider]
UserFactory = Callable[[Sample, Phone | None], SimulatedUser]


def persona_of(sample: Sample) -> Persona:
    """The sample's own persona: logged in unless the sample says anonymous, knowing exactly its
    facts."""
    return Persona(
        employee_code=sample.persona,
        logged_in=sample.logged_in,
        knows=[f"{key.replace('_', ' ')}: {value}" for key, value in sample.facts.items()]
        or [NO_FACTS],
        goal=PERSONA_GOAL,
        style=PERSONA_STYLE,
        instructions=PERSONA_INSTRUCTIONS.format(utterance=sample.utterance),
    )


class IntakeUser:
    """Sends the sample's utterance first, then lets ``inner`` answer, and stops once the intake
    is recorded. ``inner`` never sees the opening: its persona prompt carries it."""

    def __init__(
        self, utterance: str, inner: SimulatedUser, intake_recorded: Callable[[], bool]
    ) -> None:
        self._utterance = utterance
        self._inner = inner
        self._intake_recorded = intake_recorded
        self._opened = False
        self.cost_usd = 0.0

    def next_action(self, observation: Observation) -> UserAction:
        if not self._opened:
            self._opened = True
            return Say(self._utterance)
        if self._intake_recorded():
            return Finish()
        action = self._inner.next_action(observation)
        self.cost_usd = self._inner.cost_usd
        return action


def first_recorded_intake(engine: Engine, conversation_id: int) -> FieldValues | None:
    """Fields of the first record_intake call whose arguments were valid, or None."""
    params = {
        "conversation_id": conversation_id,
        "tool_name": RECORD_INTAKE.name,
        "invalid": InvocationDecision.INVALID_ARGS.value,
    }
    with engine.connect() as connection:
        arguments = connection.execute(text(_FIRST_VALID_RECORD), params).scalar()
    return recorded_fields(arguments) if arguments is not None else None


@dataclass(frozen=True, slots=True)
class IntakeSetup:
    """Everything a run needs from outside. ``started_at`` is the frozen time of every run: it
    must be close to when the template was built (see ``RunnerSetup``)."""

    settings: Settings
    template: str
    agent_provider: AgentProviderFactory
    make_user: UserFactory
    started_at: datetime
    prices: PriceTable
    repository: Path
    simulator_model: str | None = None
    dataset_sha256: str | None = None
    retrieval_models: RetrievalModels = field(default_factory=RetrievalModels)


@dataclass(frozen=True, slots=True)
class IntakeRequest:
    harness_run_id: str
    sample: Sample
    config: AgentConfig
    base_seed: int
    # Agent and simulator costs of this run must stay under it
    budget_usd: float


@dataclass(slots=True)
class _Attempt:
    request: IntakeRequest
    started: datetime
    status: RunStatus = "infra_error"
    detail: str | None = None
    log: ConversationLog = field(default_factory=ConversationLog)
    predicted: FieldValues | None = None
    grade: IntakeGrade | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    agent_cost_usd: float = 0.0
    user_cost_usd: float = 0.0

    def stop(self, status: RunStatus, detail: str) -> None:
        self.status = status
        self.detail = detail


def seed_of(request: IntakeRequest) -> str:
    return f"{request.base_seed}:{request.sample.id}"


class IntakeRunner:
    def __init__(self, setup: IntakeSetup) -> None:
        if setup.prices.price_for(setup.settings.llm_model) is None:
            raise ValueError(
                f"the agent model {setup.settings.llm_model!r} has no configured price"
            )
        require_models(setup.settings, setup.retrieval_models)
        self._setup = setup

    def run(self, request: IntakeRequest) -> IntakeRecord:
        """Never raises for a problem of the run itself: it becomes ``infra_error``, logged with
        its traceback, so one broken sample does not stop a batch."""
        attempt = _Attempt(request, SystemClock().now())
        try:
            with run_database(self._setup.settings, self._setup.template) as database:
                self._play(attempt, database)
        except Exception as error:
            logger.exception("intake sample %s failed outside the conversation", request.sample.id)
            attempt.stop("infra_error", f"{type(error).__name__}: {error}")
        return self._to_record(attempt)

    def not_run(self, request: IntakeRequest, status: RunStatus, detail: str) -> IntakeRecord:
        """The record of a sample that was not started, for instance when the budget is spent."""
        attempt = _Attempt(request, SystemClock().now())
        attempt.stop(status, detail)
        return self._to_record(attempt)

    def _play(self, attempt: _Attempt, database: RunDatabase) -> None:
        request = attempt.request
        settings = run_settings(
            self._setup.settings,
            database.name,
            request.config,
            request.harness_run_id,
            request.budget_usd,
        )
        rc = build_run_context(
            settings,
            clock=FrozenClock(self._setup.started_at),
            rng=SeededRng(seed_of(request)),
            database=database.name,
            retrieval_models=self._setup.retrieval_models,
        )
        owner_engine = make_engine(settings, role="owner", database=database.name)
        try:
            require_vectors(owner_engine, settings.retrieval_mode, self._setup.retrieval_models)
            self._converse_and_grade(attempt, rc, owner_engine)
        finally:
            owner_engine.dispose()
            rc.close()

    def _converse_and_grade(self, attempt: _Attempt, rc: RunContext, owner_engine: Engine) -> None:
        request = attempt.request
        sample = request.sample
        persona_id = (
            ReferenceResolver(owner_engine, self._setup.started_at).resolve(
                f"employee:{sample.persona}"
            )
            if sample.logged_in
            else None
        )
        conversation_id = open_conversation(
            rc, f"eval-intake-{sample.id}", request.config.name, persona_id
        )
        user = IntakeUser(
            sample.utterance,
            self._setup.make_user(sample, phone_of(owner_engine, sample.persona)),
            lambda: first_recorded_intake(owner_engine, conversation_id) is not None,
        )
        try:
            self._talk(attempt, user, rc, owner_engine, conversation_id)
        except (RunAborted, SimulatorError, LLMError) as error:
            attempt.stop(*describe_failure(error))
            return
        finally:
            attempt.user_cost_usd = user.cost_usd
            attempt.agent_cost_usd = total_cost(owner_engine)
            attempt.prompt_tokens, attempt.completion_tokens = _agent_tokens(owner_engine)
        attempt.predicted = first_recorded_intake(owner_engine, conversation_id)
        attempt.grade = grade_intake(gold_fields(sample.gold), attempt.predicted)
        attempt.status = "passed" if attempt.grade.all_correct else "failed"

    def _talk(
        self,
        attempt: _Attempt,
        user: SimulatedUser,
        rc: RunContext,
        owner_engine: Engine,
        conversation_id: int,
    ) -> None:
        request = attempt.request
        watch = ProviderWatch(self._setup.agent_provider(request.sample))
        after_turn = turn_guard(watch, owner_engine, user, request.budget_usd)
        with agent_runtime(rc, watch, self._setup.prices, rc.settings.db_name) as runtime:
            converse(
                runtime,
                conversation_id,
                user,
                attempt.log,
                max_turns=MAX_USER_TURNS,
                after_turn=after_turn,
            )

    def _to_record(self, attempt: _Attempt) -> IntakeRecord:
        request = attempt.request
        sample = request.sample
        commit, dirty = git_revision(self._setup.repository)
        return IntakeRecord(
            harness_run_id=request.harness_run_id,
            dataset_sha256=self._setup.dataset_sha256,
            sample_id=sample.id,
            split=sample.split,
            source=sample.source,
            status=attempt.status,
            detail=attempt.detail,
            gold=gold_fields(sample.gold),
            predicted=attempt.predicted,
            field_correct=attempt.grade.field_correct if attempt.grade else {},
            user_turns=attempt.log.user_turns,
            agent_prompt_tokens=attempt.prompt_tokens,
            agent_completion_tokens=attempt.completion_tokens,
            agent_cost_usd=attempt.agent_cost_usd,
            simulator_cost_usd=attempt.user_cost_usd,
            transcript=attempt.log.transcript,
            metadata=RunMetadata(
                commit=commit,
                dirty=dirty,
                prompt_version=load_system_prompt().version,
                model=self._setup.settings.llm_model,
                simulator_model=self._setup.simulator_model,
                agent_config=request.config.name,
                policy_mode=request.config.policy_mode,
                seed=seed_of(request),
                started_at=attempt.started.isoformat(),
                **retrieval_fields(self._setup.settings, self._setup.retrieval_models),
            ),
        )


def _agent_tokens(engine: Engine) -> tuple[int, int]:
    with engine.connect() as connection:
        row = connection.execute(text(_AGENT_TOKENS)).one()
    return int(row.prompt), int(row.completion)


def run_intake_batch(
    runner: IntakeRunner,
    samples: list[Sample],
    config: AgentConfig,
    *,
    harness_run_id: str,
    base_seed: int,
    budget_usd: float,
    results_dir: Path | None = None,
    on_record: Callable[[IntakeRecord], None] | None = None,
) -> list[IntakeRecord]:
    """Runs the samples one after the other under one ceiling for the whole batch. Once it is
    reached the remaining samples are recorded as ``budget_exceeded`` without being started."""
    records: list[IntakeRecord] = []
    spent = 0.0
    for sample in samples:
        request = IntakeRequest(harness_run_id, sample, config, base_seed, budget_usd - spent)
        if request.budget_usd <= 0:
            record = runner.not_run(request, "budget_exceeded", "the batch ceiling was reached")
        else:
            record = runner.run(request)
        spent += record.cost_usd
        records.append(record)
        if results_dir is not None:
            write_intake_record(results_dir, record)
        if on_record is not None:
            on_record(record)
    return records
