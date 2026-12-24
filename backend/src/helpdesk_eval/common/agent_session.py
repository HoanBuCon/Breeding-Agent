"""What every evaluation run needs to talk to the real runtime: its settings, a conversation,
the chat service itself, and the guard that watches each turn. Shared by the scenario runner and the
intake runner so both spend and abort the same way."""

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime

from sqlalchemy import Engine, text

from agent67.checkpoint import open_checkpointer
from agent67.llm.pricing import PriceTable
from agent67.llm.provider import (
    ChatMessage,
    ChatOptions,
    ChatProvider,
    ChatResult,
    LLMError,
)
from agent67.runtime import APOLOGY, build_runtime, metered_provider
from helpdesk import assembly
from helpdesk.chat.service import ChatService, TurnResult
from helpdesk.contract.tools import ToolSchema
from helpdesk.core.clock import FrozenClock
from helpdesk.core.config import IdentityProvider, Settings, TicketDesk
from helpdesk.core.db import make_engine
from helpdesk.core.retrieval import RetrievalModels
from helpdesk.core.rng import SeededRng
from helpdesk.core.run_context import RunContext, build_run_context
from helpdesk.services.conversation import conversations
from helpdesk_eval.common.agent_configs import AgentConfig
from helpdesk_eval.common.conversation import RunAborted
from helpdesk_eval.common.database import require_vectors
from helpdesk_eval.common.records import RunStatus
from helpdesk_eval.common.simulator import SimulatedUser, SimulatorError

CLIENT_IP = "10.0.0.1"
TOTAL_COST = "SELECT COALESCE(SUM(cost_usd), 0) FROM llm_calls"
TOTAL_TOKENS = (
    "SELECT COALESCE(SUM(prompt_tokens), 0) AS prompt, "
    "COALESCE(SUM(completion_tokens), 0) AS completion FROM llm_calls"
)


class ProviderWatch:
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
        # Published numbers describe the built-in systems, whatever .env selects (INTEGRATION_SRS
        # 10.2).
        ticket_desk=TicketDesk.CORE,
        identity_provider=IdentityProvider.SIMULATED,
        # A run is one process on one database.
        agent_db_name="",
        agent_base_url="",
    )
    return Settings.model_validate(values)


@contextmanager
def run_environment(
    settings: Settings, *, started_at: datetime, seed: str, models: RetrievalModels
) -> Iterator[tuple[RunContext, Engine]]:
    """The run context of one run database (``settings.db_name``) and an owner engine on it, both
    closed on the way out. Refuses a database without the vectors the retrieval mode needs."""
    rc = build_run_context(
        settings,
        clock=FrozenClock(started_at),
        rng=SeededRng(seed),
        database=settings.db_name,
        retrieval_models=models,
    )
    owner_engine = make_engine(settings, role="owner", database=settings.db_name)
    try:
        require_vectors(owner_engine, settings.retrieval_mode, models)
        yield rc, owner_engine
    finally:
        owner_engine.dispose()
        rc.close()


def open_conversation(
    rc: RunContext, client: str, agent_config: str, authenticated_id: int | None
) -> int:
    secret = rc.settings.app_secret_key.get_secret_value()
    with rc.session_factory() as session:
        opened = conversations.open_conversation(
            session,
            clock=rc.clock,
            rng=rc.rng,
            source_key=conversations.source_key(secret, client, CLIENT_IP),
            authenticated_employee_id=authenticated_id,
            agent_config=agent_config,
        )
        session.commit()
        return opened.conversation.id


@contextmanager
def chat_service(
    rc: RunContext, provider: ChatProvider, prices: PriceTable, database: str
) -> Iterator[ChatService]:
    """The chat service over a real agent in this process, on the run database."""
    wiring = assembly.wire(rc)
    metered = metered_provider(rc, provider, prices)
    with open_checkpointer(rc.settings, database) as checkpointer:
        yield wiring.chat(
            build_runtime(rc, core=wiring.core, metered=metered, checkpointer=checkpointer)
        )


def total_cost(engine: Engine) -> float:
    with engine.connect() as connection:
        return float(connection.execute(text(TOTAL_COST)).scalar_one())


def total_tokens(engine: Engine) -> tuple[int, int]:
    """Prompt and completion tokens of every agent model call in the run database."""
    with engine.connect() as connection:
        row = connection.execute(text(TOTAL_TOKENS)).one()
    return int(row.prompt), int(row.completion)


def turn_guard(
    watch: ProviderWatch, engine: Engine, user: SimulatedUser, budget_usd: float
) -> Callable[[TurnResult], None]:
    """The ``after_turn`` hook: raises ``RunAborted`` when the agent's model failed during the
    turn or when agent and simulated user together reached the run's ceiling."""

    def after_turn(result: TurnResult) -> None:
        model_failed = watch.take_failures()
        if model_failed and result.reply and result.reply.startswith(APOLOGY):
            raise RunAborted("infra_error", "the agent's model failed during a turn")
        spent = total_cost(engine) + user.cost_usd
        if spent >= budget_usd:
            raise RunAborted("budget_exceeded", f"the run spent {spent:.4f} USD")

    return after_turn


def describe_failure(error: RunAborted | SimulatorError | LLMError) -> tuple[RunStatus, str]:
    """Status and detail of a run that stopped without a verdict on the agent."""
    if isinstance(error, RunAborted):
        return error.status, error.detail
    if isinstance(error, SimulatorError):
        return "simulator_error", str(error)
    return "infra_error", f"the simulated user's model failed: {error}"
