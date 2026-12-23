"""A batch of runs: every selected scenario, repeat and agent configuration, under one cost
ceiling (EVALUATION_PLAN section 5.2)."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import partial
from pathlib import Path

from helpdesk.core.clock import SystemClock
from helpdesk_eval.agent_configs import AgentConfig
from helpdesk_eval.catalog import LoadedScenario
from helpdesk_eval.results import RunRecord, write_record
from helpdesk_eval.run_support import run_under_ceiling
from helpdesk_eval.runner import Runner, RunRequest


@dataclass(frozen=True, slots=True)
class HarnessPlan:
    scenarios: Sequence[LoadedScenario]
    configs: Sequence[AgentConfig]
    repeats: int
    base_seed: int
    # For the whole batch: agent and simulator together
    budget_usd: float


def new_harness_run_id() -> str:
    return SystemClock().now().strftime("%Y%m%dT%H%M%SZ")


def run_harness(
    runner: Runner,
    plan: HarnessPlan,
    harness_run_id: str,
    *,
    results_dir: Path | None = None,
    on_record: Callable[[RunRecord], None] | None = None,
) -> list[RunRecord]:
    """Runs scenario by scenario, repeat by repeat, and the configurations of one repeat one
    after the other, so a pair that is compared was run close in time."""
    requests = (
        partial(RunRequest, harness_run_id, loaded, config, repeat_index, plan.base_seed)
        for loaded in plan.scenarios
        for repeat_index in range(plan.repeats)
        for config in plan.configs
    )
    write = partial(write_record, results_dir) if results_dir is not None else None
    return run_under_ceiling(runner, requests, plan.budget_usd, (write, on_record))
