"""What the scenario, intake and document runners share: the checks before a batch, the guard
around one run, the metadata of its record and the cost ceiling of a batch."""

import logging
from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path
from typing import Protocol

from helpdesk.agent.llm.pricing import PriceTable
from helpdesk.agent.prompts import load_system_prompt
from helpdesk.core.clock import SystemClock
from helpdesk.core.config import Settings
from helpdesk.core.retrieval import RetrievalModels
from helpdesk_eval.common.agent_configs import AgentConfig
from helpdesk_eval.common.database import RunDatabase, run_database
from helpdesk_eval.common.records import RunMetadata, RunStatus, git_revision
from helpdesk_eval.common.retrieval_setup import require_models, retrieval_fields

logger = logging.getLogger(__name__)

CEILING_REACHED = "the batch ceiling was reached"


class Attempt(Protocol):
    """What is known about one run so far."""

    def stop(self, status: RunStatus, detail: str) -> None: ...


class Costed(Protocol):
    @property
    def cost_usd(self) -> float: ...


def require_runnable(settings: Settings, prices: PriceTable, models: RetrievalModels) -> None:
    """Refuse a setup whose cost could not be counted or that would retrieve in another mode."""
    if prices.price_for(settings.llm_model) is None:
        raise ValueError(f"the agent model {settings.llm_model!r} has no configured price")
    require_models(settings, models)


def run_guarded[A: Attempt](
    attempt: A,
    settings: Settings,
    template: str,
    play: Callable[[A, RunDatabase], None],
    *,
    label: str,
) -> None:
    """Play ``attempt`` on its own database. Never raises for a problem of the run itself: it
    becomes ``infra_error``, logged with its traceback, so one broken run does not stop a
    batch."""
    try:
        with run_database(settings, template) as database:
            play(attempt, database)
    except Exception as error:
        logger.exception("%s failed outside the conversation", label)
        attempt.stop("infra_error", f"{type(error).__name__}: {error}")


def run_metadata(
    settings: Settings,
    models: RetrievalModels,
    *,
    repository: Path,
    config: AgentConfig,
    seed: str,
    started: datetime,
    simulator_model: str | None = None,
) -> RunMetadata:
    commit, dirty = git_revision(repository)
    return RunMetadata(
        commit=commit,
        dirty=dirty,
        prompt_version=load_system_prompt().version,
        model=settings.llm_model,
        simulator_model=simulator_model,
        agent_config=config.name,
        policy_mode=config.policy_mode,
        seed=seed,
        started_at=started.isoformat(),
        **retrieval_fields(settings, models),
    )


class BatchRunner[Q, R](Protocol):
    def run(self, request: Q, /) -> R: ...

    def not_run(self, request: Q, status: RunStatus, detail: str, /) -> R: ...


def run_under_ceiling[Q, R: Costed](
    runner: BatchRunner[Q, R],
    requests: Iterable[Callable[[float], Q]],
    budget_usd: float,
    on_records: Iterable[Callable[[R], object] | None],
) -> list[R]:
    """One run after the other. Each element of ``requests`` builds its request from what is left
    of the budget. Once the ceiling is reached the remaining runs are recorded as
    ``budget_exceeded`` without being started, so the batch still ends with a complete list."""
    callbacks = [callback for callback in on_records if callback is not None]
    records: list[R] = []
    spent = 0.0
    for request_with in requests:
        left = budget_usd - spent
        request = request_with(left)
        if left <= 0:
            record = runner.not_run(request, "budget_exceeded", CEILING_REACHED)
        else:
            record = runner.run(request)
        spent += record.cost_usd
        records.append(record)
        for callback in callbacks:
            callback(record)
    return records


def new_harness_run_id() -> str:
    return SystemClock().now().strftime("%Y%m%dT%H%M%SZ")
