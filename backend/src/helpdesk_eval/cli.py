"""``helpdesk-eval``: run scenarios or the intake benchmark against the real LLM and report. Calls
the model, so it costs money; the test split additionally needs ``--allow-test-split``."""

import io
import logging
import sys
from pathlib import Path
from typing import Annotated, cast, get_args

import typer

from helpdesk.agent.llm.openai_compat import OpenAICompatProvider
from helpdesk.agent.llm.pricing import PriceTable
from helpdesk.core import db_admin
from helpdesk.core.clock import SystemClock
from helpdesk.core.config import Settings
from helpdesk.services.knowledge.onnx_models import load_retrieval_models
from helpdesk.services.knowledge.search import RetrievalMode
from helpdesk_eval.agent_configs import agent_config
from helpdesk_eval.catalog import (
    CORE_SUITE,
    SUITES,
    FrozenSplitError,
    ScenarioFilter,
    load_scenarios,
)
from helpdesk_eval.compare_runs import compare_locations
from helpdesk_eval.comparison import ComparisonRefused, markdown_comparison
from helpdesk_eval.docqa_cli import register as register_docqa
from helpdesk_eval.docqa_dataset import Split
from helpdesk_eval.docqa_retrieval import check_dataset, run_retrieval
from helpdesk_eval.harness import HarnessPlan, new_harness_run_id, run_harness
from helpdesk_eval.intake_dataset import Sample, load_samples
from helpdesk_eval.intake_report import (
    csv_intake_report,
    json_intake_report,
    markdown_intake_report,
)
from helpdesk_eval.intake_results import IntakeRecord, read_intake_records
from helpdesk_eval.intake_runner import IntakeRunner, IntakeSetup, persona_of, run_intake_batch
from helpdesk_eval.llm_user import LLMUser
from helpdesk_eval.phone import Phone
from helpdesk_eval.report import csv_report, markdown_report
from helpdesk_eval.results import RunRecord, read_records
from helpdesk_eval.runner import Runner, RunnerSetup
from helpdesk_eval.scenario import Scenario
from helpdesk_eval.simulator import SimulatedUser
from helpdesk_eval.test_lock import LockError, check_lock, hash_file, relock
from helpdesk_eval.uncertainty import (
    DEFAULT_BOOTSTRAP_SEED,
    DEFAULT_RESAMPLES,
    BootstrapSettings,
)

REPOSITORY = Path(__file__).resolve().parents[3]
DEFAULT_SCENARIOS = REPOSITORY / "eval" / "scenarios"
DEFAULT_INTAKE = REPOSITORY / "eval" / "datasets" / "intake"
DEFAULT_RESULTS = REPOSITORY / "eval" / "results"
DEFAULT_LOCK = REPOSITORY / "eval" / "TEST_LOCK.json"
DEFAULT_SEED = 20261215
REPORT_FILE = "report.md"
CSV_FILE = "runs.csv"
INTAKE_JSON_FILE = "intake_summary.json"
INTAKE_CSV_FILE = "intake_samples.csv"
TEST_SPLIT = "test"
SPLITS = ("dev", TEST_SPLIT)
RETRIEVAL_MODES = get_args(RetrievalMode)

app = typer.Typer(no_args_is_help=True, help="Evaluation harness.")
register_docqa(app)


@app.command("run")
def run(
    split: Annotated[list[str], typer.Option(help="dev or test; repeatable")] = ["dev"],  # noqa: B006
    scenario_id: Annotated[list[str], typer.Option("--id", help="Scenario id; repeatable")] = [],  # noqa: B006
    service: Annotated[list[str], typer.Option(help="Service code such as SV-04")] = [],  # noqa: B006
    tag: Annotated[list[str], typer.Option(help="Scenario tag; any match")] = [],  # noqa: B006
    suite: Annotated[str, typer.Option(help="core or ext; one per run")] = CORE_SUITE,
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
    if suite not in SUITES:
        typer.echo(f"unknown suite {suite!r}", err=True)
        raise typer.Exit(code=2)
    selection = ScenarioFilter(
        frozenset(scenario_id), frozenset(service), frozenset(tag), tuple(split), suite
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


@app.command("intake")
def intake(
    split: Annotated[str, typer.Option(help="dev or test")] = "dev",
    agent_config_name: Annotated[
        str, typer.Option("--agent-config", help="Agent configuration, A0 or A1")
    ] = "A1",
    limit: Annotated[int | None, typer.Option(min=1, help="Only the first N samples")] = None,
    sample_ids: Annotated[
        list[str], typer.Option("--ids", help="Sample id such as IN-001; repeatable")
    ] = [],  # noqa: B006
    max_usd: Annotated[float, typer.Option(help="Cost ceiling for the whole batch")] = 1.0,
    seed: Annotated[int, typer.Option(help="Base seed of the runs")] = DEFAULT_SEED,
    simulator_model: Annotated[
        str | None, typer.Option(help="Model of the simulated user; default LLM_MODEL")
    ] = None,
    template: Annotated[str, typer.Option(help="Template database")] = db_admin.TEMPLATE_DATABASE,
    dataset_dir: Path = DEFAULT_INTAKE,
    results_dir: Path = DEFAULT_RESULTS,
    allow_test_split: Annotated[
        bool, typer.Option(help="Needed to run the test split, once, after freezing")
    ] = False,
) -> None:
    """Run the intake benchmark (D2, probe mode) and write one JSON per sample plus a report."""
    logging.basicConfig(level=logging.WARNING)
    if split == TEST_SPLIT and not allow_test_split:
        typer.echo("the test split needs the explicit allow-test-split flag", err=True)
        raise typer.Exit(code=2)
    samples = _selected_samples(load_samples(dataset_dir / f"{split}.jsonl"), sample_ids, limit)
    if not samples:
        typer.echo("no sample matches the selection", err=True)
        raise typer.Exit(code=2)
    settings = Settings()  # pyright: ignore[reportCallIssue]
    runner = _intake_runner(
        settings,
        template,
        simulator_model or settings.llm_model,
        hash_file(dataset_dir / f"{split}.jsonl").sha256,
    )
    harness_run_id = new_harness_run_id()
    typer.echo(f"{len(samples)} sample(s), run {harness_run_id}")
    records = run_intake_batch(
        runner,
        samples,
        agent_config(agent_config_name),
        harness_run_id=harness_run_id,
        base_seed=seed,
        budget_usd=max_usd,
        results_dir=results_dir,
        on_record=_echo_intake_record,
    )
    _write_intake_report(results_dir / harness_run_id, records)


@app.command("intake-report")
def intake_report(
    directory: Annotated[Path, typer.Argument(help="Results of one intake run")],
) -> None:
    """Rebuild the intake report files from the sample files in a results directory."""
    _write_intake_report(directory, read_intake_records(directory))


@app.command("compare")
def compare(
    location_a: Annotated[Path, typer.Argument(help="Results of run A (folder or D3 JSON file)")],
    location_b: Annotated[Path, typer.Argument(help="Results of run B, same kind as A")],
    config_a: Annotated[
        str | None,
        typer.Option(help="Agent configuration (doc_qa mode for D3 answers) of A, if several"),
    ] = None,
    config_b: Annotated[
        str | None,
        typer.Option(help="Agent configuration (doc_qa mode for D3 answers) of B, if several"),
    ] = None,
    seed: Annotated[int, typer.Option(help="Seed of the bootstrap")] = DEFAULT_BOOTSTRAP_SEED,
    resamples: Annotated[
        int, typer.Option(min=100, help="Bootstrap resamples")
    ] = DEFAULT_RESAMPLES,
    output: Annotated[Path | None, typer.Option(help="Also write the Markdown here")] = None,
) -> None:
    """Paired comparison of two runs on the same scenarios, samples or questions (no LLM call)."""
    try:
        comparison = compare_locations(
            location_a,
            location_b,
            config_a=config_a,
            config_b=config_b,
            settings=BootstrapSettings(seed=seed, resamples=resamples),
        )
    except ComparisonRefused as error:
        typer.echo(f"not compared: {error}", err=True)
        raise typer.Exit(code=2) from error
    text = markdown_comparison(comparison)
    _use_utf8_output()
    typer.echo(text)
    if output is not None:
        output.write_text(text, encoding="utf-8")


@app.command("check-test-lock")
def check_test_lock(
    relock_name: Annotated[
        str | None, typer.Option("--relock", help="Lock or replace the lock of this test split")
    ] = None,
    reason: Annotated[str, typer.Option(help="Why; required with --relock")] = "",
    lock_file: Path = DEFAULT_LOCK,
    root: Path = REPOSITORY,
) -> None:
    """Compare every test split with the hash in eval/TEST_LOCK.json; exit 1 on a difference."""
    if relock_name is not None:
        try:
            entry = relock(lock_file, root, relock_name, reason, SystemClock().now().date())
        except LockError as error:
            typer.echo(str(error), err=True)
            raise typer.Exit(code=2) from error
        typer.echo(f"locked {relock_name}: {entry.sha256} ({entry.count})")
    elif reason:
        typer.echo("--reason only goes with --relock", err=True)
        raise typer.Exit(code=2)
    results = check_lock(lock_file, root)
    for result in results:
        label = {"match": "OK", "mismatch": "MISMATCH", "unlocked": "NOT LOCKED"}[result.state]
        typer.echo(f"{label} {result.name}: {result.detail}")
    if any(result.failed for result in results):
        raise typer.Exit(code=1)


@app.command("check-docqa")
def check_docqa() -> None:
    """Check both D3 split files against knowledge/, the fixtures and the ACL of the database."""
    problems = check_dataset(Settings())  # pyright: ignore[reportCallIssue]
    for problem in problems:
        typer.echo(problem, err=True)
    typer.echo(f"{len(problems)} problem(s)")
    if problems:
        raise typer.Exit(code=1)


@app.command("docqa-retrieval")
def docqa_retrieval(
    split: Annotated[str, typer.Option(help="dev or test")] = "dev",
    mode: Annotated[str, typer.Option(help="bm25, hybrid or hybrid_rerank")] = "bm25",
    results_dir: Path = DEFAULT_RESULTS,
    allow_test_split: Annotated[
        bool, typer.Option(help="Needed to run the test split, once, after freezing")
    ] = False,
) -> None:
    """Retrieval-level D3 evaluation (no LLM call): Recall@5, MRR@10, leaks, latency."""
    if split not in SPLITS or mode not in RETRIEVAL_MODES:
        typer.echo(f"unknown split {split!r} or mode {mode!r}", err=True)
        raise typer.Exit(code=2)
    if split == TEST_SPLIT and not allow_test_split:
        typer.echo("the test split needs the explicit allow-test-split flag", err=True)
        raise typer.Exit(code=2)
    out_dir = results_dir / f"docqa-{new_harness_run_id()}"
    report = run_retrieval(
        Settings(),  # pyright: ignore[reportCallIssue]
        cast(Split, split),
        cast(RetrievalMode, mode),
        out_dir,
    )
    typer.echo(f"{report.status}: recall@5={report.recall_at_5} leaks={report.leaked_questions}")
    typer.echo(f"report written to {out_dir}")


def _use_utf8_output() -> None:
    """The verdicts are Vietnamese; a Windows console or pipe defaults to a code page that cannot
    encode them."""
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")


def _selected_samples(samples: list[Sample], ids: list[str], limit: int | None) -> list[Sample]:
    chosen = [sample for sample in samples if not ids or sample.id in ids]
    return chosen[:limit]


def _runner(settings: Settings, template: str, simulator_model: str) -> Runner:
    prices, agent_llm, simulator_llm = _providers(settings, simulator_model)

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
            retrieval_models=load_retrieval_models(settings),
        )
    )


def _intake_runner(
    settings: Settings, template: str, simulator_model: str, dataset_sha256: str
) -> IntakeRunner:
    prices, agent_llm, simulator_llm = _providers(settings, simulator_model)

    def make_user(sample: Sample, phone: Phone | None) -> SimulatedUser:
        return LLMUser(
            simulator_llm, persona_of(sample), phone, model=simulator_model, prices=prices
        )

    return IntakeRunner(
        IntakeSetup(
            settings=settings,
            template=template,
            agent_provider=lambda sample: agent_llm,
            make_user=make_user,
            started_at=SystemClock().now(),
            prices=prices,
            simulator_model=simulator_model,
            repository=REPOSITORY,
            dataset_sha256=dataset_sha256,
            retrieval_models=load_retrieval_models(settings),
        )
    )


def _providers(
    settings: Settings, simulator_model: str
) -> tuple[PriceTable, OpenAICompatProvider, OpenAICompatProvider]:
    prices = PriceTable.from_file(settings.llm_prices_path)
    agent_llm = OpenAICompatProvider.from_settings(settings)
    simulator_llm = OpenAICompatProvider(
        model=simulator_model,
        api_key=settings.llm_api_key.get_secret_value(),
        base_url=settings.llm_base_url,
    )
    return prices, agent_llm, simulator_llm


def _echo_record(record: RunRecord) -> None:
    typer.echo(
        f"{record.scenario_id} {record.metadata.agent_config} #{record.repeat_index}: "
        f"{record.status} ({record.cost_usd:.4f} USD)"
    )


def _write_report(directory: Path, records: list[RunRecord]) -> None:
    (directory / REPORT_FILE).write_text(markdown_report(records), encoding="utf-8")
    (directory / CSV_FILE).write_text(csv_report(records), encoding="utf-8", newline="")
    typer.echo(f"report written to {directory / REPORT_FILE}")


def _echo_intake_record(record: IntakeRecord) -> None:
    typer.echo(f"{record.sample_id}: {record.status} ({record.cost_usd:.4f} USD)")


def _write_intake_report(directory: Path, records: list[IntakeRecord]) -> None:
    (directory / REPORT_FILE).write_text(markdown_intake_report(records), encoding="utf-8")
    (directory / INTAKE_JSON_FILE).write_text(json_intake_report(records), encoding="utf-8")
    (directory / INTAKE_CSV_FILE).write_text(
        csv_intake_report(records), encoding="utf-8", newline=""
    )
    typer.echo(f"report written to {directory / REPORT_FILE}")
