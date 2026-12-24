"""What the evaluation runners share, without a database."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from eval_records import run_record

from helpdesk.agent.llm.pricing import PriceTable
from helpdesk.core.retrieval import RetrievalModels
from helpdesk_eval.common.agent_configs import AGENT_CONFIGS
from helpdesk_eval.common.run_support import require_runnable
from helpdesk_eval.scenarios.harness import HarnessPlan, run_harness
from helpdesk_eval.scenarios.results import RunRecord, read_records
from helpdesk_eval.scenarios.runner import RunRequest


def test_an_agent_model_without_a_price_is_refused() -> None:
    settings: Any = SimpleNamespace(llm_model="unpriced", retrieval_mode="bm25")

    with pytest.raises(ValueError, match="'unpriced' has no configured price"):
        require_runnable(settings, PriceTable(), RetrievalModels())


class CostlyRunner:
    """Each run costs one dollar; remembers the budget it was given."""

    def __init__(self) -> None:
        self.budgets: list[float] = []

    def run(self, request: RunRequest) -> RunRecord:
        self.budgets.append(request.budget_usd)
        return self._record(request, "passed").model_copy(update={"agent_cost_usd": 1.0})

    def not_run(self, request: RunRequest, status: Any, detail: str) -> RunRecord:
        return self._record(request, status).model_copy(update={"detail": detail})

    def _record(self, request: RunRequest, status: Any) -> RunRecord:
        loaded: Any = request.loaded
        return run_record(
            loaded.name, request.repeat_index, status, config=request.config.name, run_id="batch"
        )


def test_a_scenario_batch_stops_at_its_ceiling_and_still_lists_every_run(tmp_path: Path) -> None:
    runner: Any = CostlyRunner()
    scenarios: Any = [SimpleNamespace(name="SV01-a-01"), SimpleNamespace(name="SV01-a-02")]
    plan = HarnessPlan(scenarios, list(AGENT_CONFIGS.values()), 1, 7, budget_usd=2.5)
    seen: list[RunRecord] = []

    records = run_harness(runner, plan, "batch", results_dir=tmp_path, on_record=seen.append)

    assert [(r.scenario_id, r.metadata.agent_config, r.status) for r in records] == [
        ("SV01-a-01", "A0", "passed"),
        ("SV01-a-01", "A1", "passed"),
        ("SV01-a-02", "A0", "passed"),
        ("SV01-a-02", "A1", "budget_exceeded"),
    ]
    assert runner.budgets == [2.5, 1.5, 0.5]
    assert seen == records
    assert read_records(tmp_path / "batch") == records
