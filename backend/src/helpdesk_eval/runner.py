"""One run: a scenario, an agent configuration and a repeat index, on its own database.

Order of events: create the database from the template, apply the scenario's initial state,
snapshot, let the simulated user talk to the real runtime, do the post-conversation actions,
snapshot again, grade. The database is dropped whatever happens.
"""

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from sqlalchemy import Engine

from helpdesk.agent.llm.pricing import PriceTable
from helpdesk.agent.llm.provider import ChatProvider, LLMError
from helpdesk.agent.prompts import load_system_prompt
from helpdesk.core.clock import FrozenClock, SystemClock
from helpdesk.core.config import Settings
from helpdesk.core.db import make_engine
from helpdesk.core.retrieval import RetrievalModels
from helpdesk.core.rng import SeededRng
from helpdesk.core.run_context import RunContext, build_run_context
from helpdesk.services.knowledge.search import missing_models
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
from helpdesk_eval.catalog import LoadedScenario
from helpdesk_eval.conversation import ConversationLog, RunAborted, converse
from helpdesk_eval.database import RunDatabase, require_vectors, run_database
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
    retrieval_models: RetrievalModels = field(default_factory=RetrievalModels)


@dataclass(frozen=True, slots=True)
class RunRequest:
    harness_run_id: str
    loaded: LoadedScenario
    config: AgentConfig
    repeat_index: int
    base_seed: int
    # Agent and simulator costs of this run must stay under it
    budget_usd: float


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


def seed_of(request: RunRequest) -> str:
    """Same for every agent configuration, so A0 and A1 see the same codes and passwords."""
    return f"{request.base_seed}:{request.loaded.scenario.id}:{request.repeat_index}"


class Runner:
    def __init__(self, setup: RunnerSetup) -> None:
        if setup.prices.price_for(setup.settings.llm_model) is None:
            raise ValueError(
                f"the agent model {setup.settings.llm_model!r} has no configured price"
            )
        missing = missing_models(setup.settings.retrieval_mode, setup.retrieval_models)
        if missing:
            raise ValueError(
                f"RETRIEVAL_MODE={setup.settings.retrieval_mode} needs the {' and '.join(missing)} "
                "model (uv sync --extra rag, helpdesk-admin fetch-models); the run would silently "
                "use bm25"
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
        scenario = attempt.request.loaded.scenario
        persona = scenario.persona
        resolver = ReferenceResolver(owner_engine, self._setup.started_at)
        apply_patch(owner_engine, resolver, scenario.initial_state_patch)
        tables = tables_to_capture(scenario)
        before = capture(owner_engine, tables)
        logged_in_as = resolver.resolve(f"employee:{persona.employee_code}")
        conversation_id = open_conversation(
            rc,
            f"eval-{scenario.id}-{attempt.request.repeat_index}",
            attempt.request.config.name,
            logged_in_as if persona.logged_in else None,
        )
        resolver = resolver.with_conversation(conversation_id)
        user = self._setup.make_user(
            scenario, phone_of(owner_engine, persona.employee_code), attempt.request.repeat_index
        )
        try:
            self._talk(attempt, user, rc, owner_engine, conversation_id)
        except (RunAborted, SimulatorError, LLMError) as error:
            attempt.stop(*describe_failure(error))
            return
        finally:
            attempt.user_cost_usd = user.cost_usd
            attempt.agent_cost_usd = total_cost(owner_engine)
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
        watch = ProviderWatch(
            self._setup.agent_provider(request.loaded.scenario, request.repeat_index)
        )
        after_turn = turn_guard(watch, owner_engine, user, request.budget_usd)
        started = time.perf_counter()
        with agent_runtime(rc, watch, self._setup.prices, rc.settings.db_name) as runtime:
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
