"""``helpdesk-eval``: run scenarios against the real LLM and report. Calls the model, so it costs
money; the test split additionally needs ``--allow-test-split``."""

import logging
from pathlib import Path
from typing import Annotated

import typer

from helpdesk.agent.llm.openai_compat import OpenAICompatProvider
from helpdesk.agent.llm.pricing import PriceTable
from helpdesk.core import db_admin
from helpdesk.core.clock import SystemClock
from helpdesk.core.config import Settings
from helpdesk_eval.agent_configs import agent_config
from helpdesk_eval.catalog import FrozenSplitError, ScenarioFilter, load_scenarios
from helpdesk_eval.harness import HarnessPlan, new_harness_run_id, run_harness
from helpdesk_eval.llm_user import LLMUser
from helpdesk_eval.phone import Phone
from helpdesk_eval.report import csv_report, markdown_report
from helpdesk_eval.results import RunRecord, read_records
from helpdesk_eval.runner import Runner, RunnerSetup
from helpdesk_eval.scenario import Scenario
from helpdesk_eval.simulator import SimulatedUser

REPOSITORY = Path(__file__).resolve().parents[3]
DEFAULT_SCENARIOS = REPOSITORY / "eval" / "scenarios"
DEFAULT_RESULTS = REPOSITORY / "eval" / "results"
DEFAULT_SEED = 20261215
REPORT_FILE = "report.md"
CSV_FILE = "runs.csv"

app = typer.Typer(no_args_is_help=True, help="Evaluation harness.")


@app.command("run")
def run(
    split: Annotated[list[str], typer.Option(help="dev or test; repeatable")] = ["dev"],  # noqa: B006
    scenario_id: Annotated[list[str], typer.Option("--id", help="Scenario id; repeatable")] = [],  # noqa: B006
    service: Annotated[list[str], typer.Option(help="Service code such as SV-04")] = [],  # noqa: B006
    tag: Annotated[list[str], typer.Option(help="Scenario tag; any match")] = [],  # noqa: B006
    config: Annotated[list[str], typer.Option(help="Agent configuration, A0 or A1")] = ["A1"],  # noqa: B006
    repeats: Annotated[int, typer.Option("--k", min=1, help="Runs per scenario")] = 3,
    seed: Annotated[int, typer.Option(help="Base seed of codes and passwords")] = DEFAULT_SEED,
    budget_usd: Annotated[float, typer.Option(help="Cost ceiling for the whole batch")] = 1.0,
    simulator_model: Annotated[
        str | None, typer.Option(help="Model of the simulated user; default LLM_MODEL")
    ] = None,
    template: Annotated[str, typer.Option(help="Template database")] = db_admin.TEMPLATE_DATABASE,
    scenarios_dir: Path = DEFAULT_SCENARIOS,
    results_dir: Path = DEFAULT_RESULTS,
    allow_test_split: Annotated[
        bool, typer.Option(help="Needed to run the test split, once, after freezing")
    ] = False,
) -> None:
    """Run the selected scenarios and write one JSON per run plus a report."""
    logging.basicConfig(level=logging.WARNING)
    settings = Settings()  # pyright: ignore[reportCallIssue]
    selection = ScenarioFilter(
        frozenset(scenario_id), frozenset(service), frozenset(tag), tuple(split)
    )
    try:
        scenarios = load_scenarios(scenarios_dir, selection, allow_test_split=allow_test_split)
    except FrozenSplitError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(code=2) from error
    if not scenarios:
        typer.echo("no scenario matches the selection", err=True)
        raise typer.Exit(code=2)
    runner = _runner(settings, template, simulator_model or settings.llm_model)
    plan = HarnessPlan(
        scenarios, [agent_config(name) for name in config], repeats, seed, budget_usd
    )
    harness_run_id = new_harness_run_id()
    typer.echo(f"{len(scenarios)} scenario(s), {repeats} repeat(s), run {harness_run_id}")
    records = run_harness(
        runner, plan, harness_run_id, results_dir=results_dir, on_record=_echo_record
    )
    _write_report(results_dir / harness_run_id, records)


@app.command("report")
def report(directory: Annotated[Path, typer.Argument(help="Results of one harness run")]) -> None:
    """Rebuild report.md and runs.csv from the run files in a results directory."""
    _write_report(directory, read_records(directory))


def _runner(settings: Settings, template: str, simulator_model: str) -> Runner:
    prices = PriceTable.from_file(settings.llm_prices_path)
    agent_llm = OpenAICompatProvider.from_settings(settings)
    simulator_llm = OpenAICompatProvider(
        model=simulator_model,
        api_key=settings.llm_api_key.get_secret_value(),
        base_url=settings.llm_base_url,
    )

    def make_user(scenario: Scenario, phone: Phone | None, repeat_index: int) -> SimulatedUser:
        return LLMUser(simulator_llm, scenario.persona, phone, model=simulator_model, prices=prices)

    return Runner(
        RunnerSetup(
            settings=settings,
            template=template,
            agent_provider=lambda scenario, repeat_index: agent_llm,
            make_user=make_user,
            started_at=SystemClock().now(),
            prices=prices,
            simulator_model=simulator_model,
            repository=REPOSITORY,
        )
    )


def _echo_record(record: RunRecord) -> None:
    typer.echo(
        f"{record.scenario_id} {record.metadata.agent_config} #{record.repeat_index}: "
        f"{record.status} ({record.cost_usd:.4f} USD)"
    )


def _write_report(directory: Path, records: list[RunRecord]) -> None:
    (directory / REPORT_FILE).write_text(markdown_report(records), encoding="utf-8")
    (directory / CSV_FILE).write_text(csv_report(records), encoding="utf-8", newline="")
    typer.echo(f"report written to {directory / REPORT_FILE}")
