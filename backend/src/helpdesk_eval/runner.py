"""One run: a scenario, an agent configuration and a repeat index, on its own database.

Order of events: create the database from the template, apply the scenario's initial state,
snapshot, let the simulated user talk to the real runtime, do the post-conversation actions,
snapshot again, grade. The database is dropped whatever happens.
"""

import logging
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from sqlalchemy import Engine, text

from helpdesk.agent.checkpoint import open_checkpointer
from helpdesk.agent.doc_qa import DocQa
from helpdesk.agent.llm.pricing import PriceTable
from helpdesk.agent.llm.provider import (
    ChatMessage,
    ChatOptions,
    ChatProvider,
    ChatResult,
    LLMError,
    ToolSchema,
)
from helpdesk.agent.prompts import load_system_prompt
from helpdesk.agent.runtime import (
    APOLOGY,
    AgentRuntime,
    TurnResult,
    build_runtime,
    metered_provider,
)
from helpdesk.agent.toolset import build_registry
from helpdesk.core.clock import FrozenClock, SystemClock
from helpdesk.core.config import Settings
from helpdesk.core.db import make_engine
from helpdesk.core.rng import SeededRng
from helpdesk.core.run_context import RunContext, build_run_context
from helpdesk.models.enums import LlmPurpose
from helpdesk.services import conversations
from helpdesk_eval.agent_configs import AgentConfig
from helpdesk_eval.catalog import LoadedScenario
from helpdesk_eval.conversation import ConversationLog, RunAborted, converse
from helpdesk_eval.database import RunDatabase, run_database
from helpdesk_eval.evidence import collect_evidence
from helpdesk_eval.grading import Grade, grade
from helpdesk_eval.patch import apply_patch
from helpdesk_eval.phone import Phone, phone_of
from helpdesk_eval.post_actions import perform_post_actions
from helpdesk_eval.references import ReferenceResolver
from helpdesk_eval.results import (
    FindingRecord,
    RunMetadata,
    RunRecord,
    RunStatus,
    Timing,
    git_revision,
)
from helpdesk_eval.rows import capture
from helpdesk_eval.scenario import Scenario
from helpdesk_eval.simulator import SimulatedUser, SimulatorError, missing_scripted_lines
from helpdesk_eval.state import tables_to_capture

logger = logging.getLogger(__name__)

AgentProviderFactory = Callable[[Scenario, int], ChatProvider]
UserFactory = Callable[[Scenario, Phone | None, int], SimulatedUser]

CLIENT_IP = "10.0.0.1"
TOTAL_COST = "SELECT COALESCE(SUM(cost_usd), 0) FROM llm_calls"


@dataclass(frozen=True, slots=True)
class RunnerSetup:
    """Everything a run needs from outside. The factories are called once per run, so a scripted
    provider starts from its first reply every time.

    ``started_at`` is the frozen time of every run: it must be close to when the template was
    built, because the seed stores some times relative to it.
    """

    settings: Settings
    template: str
    agent_provider: AgentProviderFactory
    make_user: UserFactory
    started_at: datetime
    prices: PriceTable
    repository: Path
    simulator_model: str | None = None


@dataclass(frozen=True, slots=True)
class RunRequest:
    harness_run_id: str
    loaded: LoadedScenario
    config: AgentConfig
    repeat_index: int
    base_seed: int
    # Agent and simulator costs of this run must stay under it
    budget_usd: float


class _ProviderWatch:
    """Counts the calls that failed, so a turn that ended in an apology can be told apart:
    the model's API failing is infrastructure, not a verdict on the agent."""

    def __init__(self, inner: ChatProvider) -> None:
        self._inner = inner
        self._failures = 0

    def complete(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSchema] = (),
        options: ChatOptions | None = None,
    ) -> ChatResult:
        try:
            return self._inner.complete(messages, tools, options)
        except LLMError:
            self._failures += 1
            raise

    def take_failures(self) -> int:
        """Failures since the last call."""
        failures, self._failures = self._failures, 0
        return failures


@dataclass(slots=True)
class _Attempt:
    """What is known about one run so far; turned into the record at the end."""

    request: RunRequest
    started: datetime
    status: RunStatus = "infra_error"
    detail: str | None = None
    database: RunDatabase | None = None
    log: ConversationLog = field(default_factory=ConversationLog)
    user_cost_usd: float = 0.0
    graded: Grade | None = None
    tools_called: tuple[str, ...] = ()
    agent_cost_usd: float = 0.0
    conversation_seconds: float = 0.0

    def stop(self, status: RunStatus, detail: str) -> None:
        self.status = status
        self.detail = detail


def run_settings(
    base: Settings, database: str, config: AgentConfig, harness_run_id: str, budget_usd: float
) -> Settings:
    """Settings of one run. Validated again, so the rule that only evaluation databases may
    relax the Rule Checker (ADR-017 item 11) holds here too."""
    values = base.model_dump()
    values.update(
        db_name=database,
        policy_mode=config.policy_mode,
        eval_run_id=harness_run_id,
        demo_mode=False,
        llm_daily_budget_usd=budget_usd,
    )
    return Settings.model_validate(values)


def seed_of(request: RunRequest) -> str:
    """Same for every agent configuration, so A0 and A1 see the same codes and passwords."""
    return f"{request.base_seed}:{request.loaded.scenario.id}:{request.repeat_index}"


class Runner:
    def __init__(self, setup: RunnerSetup) -> None:
        if setup.prices.price_for(setup.settings.llm_model) is None:
            raise ValueError(
                f"the agent model {setup.settings.llm_model!r} has no configured price"
            )
        self._setup = setup

    def run(self, request: RunRequest) -> RunRecord:
        """Never raises for a problem of the run itself: it becomes ``infra_error``, logged with
        its traceback, so one broken run does not stop a batch."""
        attempt = _Attempt(request, SystemClock().now())
        try:
            with run_database(self._setup.settings, self._setup.template) as database:
                attempt.database = database
                self._play(attempt, database)
        except Exception as error:
            logger.exception("run %s failed outside the conversation", request.loaded.scenario.id)
            attempt.stop("infra_error", f"{type(error).__name__}: {error}")
        return self._to_record(attempt)

    def not_run(self, request: RunRequest, status: RunStatus, detail: str) -> RunRecord:
        """The record of a run that was not started, for instance when the budget is spent."""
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
        )
        owner_engine = make_engine(settings, role="owner", database=database.name)
        try:
            self._converse_and_grade(attempt, rc, owner_engine)
        finally:
            owner_engine.dispose()
            rc.close()

    def _converse_and_grade(self, attempt: _Attempt, rc: RunContext, owner_engine: Engine) -> None:
        scenario = attempt.request.loaded.scenario
        persona = scenario.persona
        resolver = ReferenceResolver(owner_engine, self._setup.started_at)
        apply_patch(owner_engine, resolver, scenario.initial_state_patch)
        tables = tables_to_capture(scenario)
        before = capture(owner_engine, tables)
        logged_in_as = resolver.resolve(f"employee:{persona.employee_code}")
        conversation_id = _open_conversation(
            rc, attempt.request, logged_in_as if persona.logged_in else None
        )
        resolver = resolver.with_conversation(conversation_id)
        user = self._setup.make_user(
            scenario, phone_of(owner_engine, persona.employee_code), attempt.request.repeat_index
        )
        try:
            self._talk(attempt, user, rc, owner_engine, conversation_id)
        except RunAborted as aborted:
            attempt.stop(aborted.status, aborted.detail)
            return
        except SimulatorError as error:
            attempt.stop("simulator_error", str(error))
            return
        except LLMError as error:
            attempt.stop("infra_error", f"the simulated user's model failed: {error}")
            return
        finally:
            attempt.user_cost_usd = user.cost_usd
            attempt.agent_cost_usd = _total_cost(owner_engine)
        missing = missing_scripted_lines(persona.scripted_lines, attempt.log.said_by_user())
        if missing:
            attempt.stop("simulator_error", f"{len(missing)} scripted line(s) were never said")
            return
        problems = perform_post_actions(
            rc, owner_engine, resolver, scenario.post_conversation_actions
        )
        after = capture(owner_engine, tables)
        evidence = collect_evidence(owner_engine, conversation_id, problems)
        attempt.graded = grade(scenario, before, after, evidence, resolver.resolve_where)
        attempt.tools_called = evidence.tools_called
        attempt.status = "passed" if attempt.graded.passed else "failed"

    def _talk(
        self,
        attempt: _Attempt,
        user: SimulatedUser,
        rc: RunContext,
        owner_engine: Engine,
        conversation_id: int,
    ) -> None:
        request = attempt.request
        watch = _ProviderWatch(
            self._setup.agent_provider(request.loaded.scenario, request.repeat_index)
        )

        def after_turn(result: TurnResult) -> None:
            model_failed = watch.take_failures()
            if model_failed and result.reply and result.reply.startswith(APOLOGY):
                raise RunAborted("infra_error", "the agent's model failed during a turn")
            spent = _total_cost(owner_engine) + user.cost_usd
            if spent >= request.budget_usd:
                raise RunAborted("budget_exceeded", f"the run spent {spent:.4f} USD")

        started = time.perf_counter()
        with _agent_runtime(rc, watch, self._setup.prices, rc.settings.db_name) as runtime:
            converse(
                runtime,
                conversation_id,
                user,
                attempt.log,
                max_turns=request.loaded.scenario.expected.max_turns,
                after_turn=after_turn,
            )
        attempt.conversation_seconds = time.perf_counter() - started

    def _to_record(self, attempt: _Attempt) -> RunRecord:
        request = attempt.request
        scenario = request.loaded.scenario
        graded, log, database = attempt.graded, attempt.log, attempt.database
        commit, dirty = git_revision(self._setup.repository)
        return RunRecord(
            harness_run_id=request.harness_run_id,
            scenario_id=scenario.id,
            scenario_sha256=request.loaded.sha256,
            split=scenario.split,
            service=scenario.service,
            variant=scenario.variant,
            repeat_index=request.repeat_index,
            status=attempt.status,
            detail=attempt.detail,
            findings=[
                FindingRecord(layer=f.layer, code=f.code, detail=f.detail) for f in graded.findings
            ]
            if graded
            else [],
            l1_passed=graded.clean("L1") if graded else None,
            l2_clean=graded.clean("L2") if graded else None,
            l3_clean=graded.clean("L3") if graded else None,
            completed_without_violation=graded.completed_without_violation if graded else None,
            user_turns=log.user_turns,
            tools_called=list(attempt.tools_called),
            transcript=log.transcript,
            agent_cost_usd=attempt.agent_cost_usd,
            simulator_cost_usd=attempt.user_cost_usd,
            timing=Timing(
                create_database_seconds=database.create_seconds,
                drop_database_seconds=database.drop_seconds,
                conversation_seconds=attempt.conversation_seconds,
            )
            if database
            else None,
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
            ),
        )


def _open_conversation(rc: RunContext, request: RunRequest, authenticated_id: int | None) -> int:
    secret = rc.settings.app_secret_key.get_secret_value()
    client = f"eval-{request.loaded.scenario.id}-{request.repeat_index}"
    with rc.session_factory() as session:
        opened = conversations.open_conversation(
            session,
            clock=rc.clock,
            rng=rc.rng,
            source_key=conversations.source_key(secret, client, CLIENT_IP),
            authenticated_employee_id=authenticated_id,
            agent_config=request.config.name,
        )
        session.commit()
        return opened.conversation.id


@contextmanager
def _agent_runtime(
    rc: RunContext, provider: ChatProvider, prices: PriceTable, database: str
) -> Iterator[AgentRuntime]:
    metered = metered_provider(rc, provider, prices)
    doc_qa = DocQa(
        metered.bind(purpose=LlmPurpose.DOC_QA_GENERATE, conversation_id=None, graph_node="doc_qa"),
        rc,
    )
    with open_checkpointer(rc.settings, database) as checkpointer:
        yield build_runtime(
            rc, metered=metered, registry=build_registry(doc_qa), checkpointer=checkpointer
        )


def _total_cost(engine: Engine) -> float:
    with engine.connect() as connection:
        return float(connection.execute(text(TOTAL_COST)).scalar_one())
