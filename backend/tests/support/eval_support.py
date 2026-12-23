"""Building blocks for harness tests: a seeded template, scripted agents and scripted users."""

import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from graph_support import FAST_RETRY, PRICES
from psycopg import sql

from helpdesk.agent.checkpoint import setup_checkpoint_tables
from helpdesk.agent.llm.fake import FAKE_MODEL, FakeProvider, Step
from helpdesk.core import db_admin
from helpdesk.core.clock import SystemClock
from helpdesk.core.config import Settings
from helpdesk.core.retrieval import RetrievalModels
from helpdesk.models import schema
from helpdesk.seed import populate
from helpdesk_eval.common.phone import Phone
from helpdesk_eval.common.simulator import EnterCodeFromPhone as EnterCodeFromPhone
from helpdesk_eval.common.simulator import ScriptedUser, SimulatedUser, UserAction
from helpdesk_eval.scenarios.catalog import LoadedScenario, ScenarioFilter, load_scenarios
from helpdesk_eval.scenarios.runner import Runner, RunnerSetup, RunRequest
from helpdesk_eval.scenarios.scenario import Scenario

# One template per test database, so two suites running side by side do not drop each other's.
TEMPLATE = f"{os.environ.get('HELPDESK_TEST_DB', db_admin.TEST_DATABASE)}_eval_seed"
SCENARIO_ROOT = Path(__file__).resolve().parents[3] / "eval" / "scenarios"
RUN_STARTED = datetime(2026, 12, 16, 8, 0, tzinfo=UTC)


def build_template(settings: Settings, name: str = TEMPLATE) -> None:
    """The same steps as ``helpdesk-admin create-template``, without the document ingestion."""

    def hook(engine) -> None:
        populate(engine, clock=SystemClock(), secret=settings.app_secret_key.get_secret_value())
        setup_checkpoint_tables(settings, name)

    schema.create_template(settings, name, populate=hook)


def drop_database(settings: Settings, name: str) -> None:
    with db_admin.connect(settings, "admin", "postgres") as connection:
        connection.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )


def dev_scenario(scenario_id: str) -> LoadedScenario:
    (loaded,) = load_scenarios(SCENARIO_ROOT, ScenarioFilter(ids=frozenset({scenario_id})))
    return loaded


def with_changes(loaded: LoadedScenario, **expected_changes) -> LoadedScenario:
    """A copy whose ``expected`` block is changed, for scenarios that are wrong on purpose."""
    data = loaded.scenario.model_dump(mode="json")
    data["expected"].update(expected_changes)
    return LoadedScenario(Scenario.model_validate(data), loaded.path, loaded.sha256)


@dataclass(frozen=True, slots=True)
class Playbook:
    """What the scripted agent says and what the scripted user does in one scenario."""

    agent: Callable[[], Sequence[Step]]
    user: Sequence[UserAction | EnterCodeFromPhone]


def eval_settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"llm_model": FAKE_MODEL, "demo_mode": False})


def make_runner(
    settings: Settings,
    playbook: Playbook,
    template: str = TEMPLATE,
    *,
    retrieval_models: RetrievalModels | None = None,
    retrieval_mode: str = "bm25",
) -> Runner:
    def agent(scenario: Scenario, repeat_index: int) -> FakeProvider:
        return FakeProvider(playbook.agent())

    def user(scenario: Scenario, phone: Phone | None, repeat_index: int) -> SimulatedUser:
        return ScriptedUser(playbook.user, phone)

    return Runner(
        RunnerSetup(
            settings=eval_settings(settings).model_copy(update={"retrieval_mode": retrieval_mode}),
            template=template,
            agent_provider=agent,
            make_user=user,
            started_at=RUN_STARTED,
            prices=PRICES,
            repository=Path(__file__).resolve().parents[3],
            retrieval_models=retrieval_models or RetrievalModels(),
        )
    )


def request_for(
    loaded: LoadedScenario,
    config,
    *,
    budget_usd: float = 10.0,
    repeat_index: int = 0,
) -> RunRequest:
    return RunRequest("test-run", loaded, config, repeat_index, 7, budget_usd)


__all__ = ["FAST_RETRY"]
