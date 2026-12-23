"""The checks before a batch, the metadata of a record and the cost ceiling of a scenario batch, without a database."""

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from eval_records import run_record

from helpdesk.agent.llm.pricing import PriceTable
from helpdesk.core.retrieval import RetrievalModels
from helpdesk_eval.agent_configs import AGENT_CONFIGS
from helpdesk_eval.harness import HarnessPlan, run_harness
from helpdesk_eval.results import RunRecord, read_records
from helpdesk_eval.run_support import require_runnable, run_metadata
from helpdesk_eval.runner import RunRequest


def test_an_agent_model_without_a_price_is_refused() -> None:
    settings: Any = SimpleNamespace(llm_model="unpriced", retrieval_mode="bm25")

    with pytest.raises(ValueError, match="'unpriced' has no configured price"):
        require_runnable(settings, PriceTable(), RetrievalModels())


@pytest.mark.parametrize(("config", "policy_mode"), [("A0", "shadow"), ("A1", "enforce")])
def test_the_metadata_names_the_configuration_and_both_models(
    tmp_path: Path, config: str, policy_mode: str
) -> None:
    settings: Any = SimpleNamespace(llm_model="m", retrieval_mode="bm25", doc_qa_mode="single")

    metadata = run_metadata(
        settings,
        RetrievalModels(),
        repository=tmp_path,
        config=AGENT_CONFIGS[config],
        seed="7:x:0",
        started=datetime(2026, 12, 23, tzinfo=UTC),
        simulator_model="user-model",
    )

    assert (metadata.agent_config, metadata.policy_mode) == (config, policy_mode)
    assert (metadata.model, metadata.simulator_model) == ("m", "user-model")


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
