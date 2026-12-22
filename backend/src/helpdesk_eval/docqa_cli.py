"""``helpdesk-eval docqa*``: D3 end to end through the real agent (E5), judging, the report and
the human check. ``docqa`` and ``docqa-judge`` call models, so they cost money."""

import logging
from pathlib import Path
from typing import Annotated, cast, get_args

import typer

from helpdesk.agent.llm.openai_compat import OpenAICompatProvider
from helpdesk.agent.llm.pricing import PriceTable
from helpdesk.core import db_admin
from helpdesk.core.clock import SystemClock
from helpdesk.core.config import DocQaModeName, RetrievalModeName, Settings
from helpdesk.services.knowledge.onnx_models import load_retrieval_models
from helpdesk_eval.docqa_batch import run_docqa_batch
from helpdesk_eval.docqa_dataset import Sample, load_samples
from helpdesk_eval.docqa_judging import JudgeCostUnknown, judge_run
from helpdesk_eval.docqa_records import DocqaRecord, read_docqa_records
from helpdesk_eval.docqa_report import (
    csv_docqa_report,
    json_docqa_report,
    markdown_docqa_report,
)
from helpdesk_eval.docqa_retrieval import DEFAULT_DATASET_DIR
from helpdesk_eval.docqa_runner import DocqaRunner, DocqaSetup
from helpdesk_eval.handcheck import (
    MIN_FRACTION,
    describe_agreement,
    read_agreement,
    write_handcheck,
)
from helpdesk_eval.harness import new_harness_run_id
from helpdesk_eval.judge import JudgeRefused, JudgeSettings, LLMJudge, build_judge
from helpdesk_eval.test_lock import hash_file

REPOSITORY = Path(__file__).resolve().parents[3]
DEFAULT_RESULTS = REPOSITORY / "eval" / "results"
DEFAULT_SEED = 20261215
DEFAULT_SAMPLE_SEED = 20261222
REPORT_FILE = "report.md"
JSON_FILE = "docqa_summary.json"
CSV_FILE = "docqa_answers.csv"
HANDCHECK_FILE = "handcheck.csv"
TEST_SPLIT = "test"


def _refuse(message: str) -> typer.Exit:
    typer.echo(message, err=True)
    return typer.Exit(code=2)


def docqa(
    split: Annotated[str, typer.Option(help="dev or test")] = "dev",
    mode: Annotated[
        list[str], typer.Option(help="single, single_expand or agentic; repeatable")
    ] = ["single"],  # noqa: B006
    repeats: Annotated[int, typer.Option(min=1, help="Runs per question and mode")] = 1,
    question_ids: Annotated[
        list[str], typer.Option("--ids", help="Question id such as DQ-001; repeatable")
    ] = [],  # noqa: B006
    limit: Annotated[int | None, typer.Option(min=1, help="Only the first N questions")] = None,
    max_usd: Annotated[float, typer.Option(help="Ceiling for agent and judge together")] = 1.0,
    retrieval_mode: Annotated[
        str | None, typer.Option(help="bm25, hybrid or hybrid_rerank; default RETRIEVAL_MODE")
    ] = None,
    no_judge: Annotated[bool, typer.Option(help="Do not call the judge in this run")] = False,
    seed: Annotated[int, typer.Option(help="Base seed of the runs")] = DEFAULT_SEED,
    template: Annotated[str, typer.Option(help="Template database")] = db_admin.TEMPLATE_DATABASE,
    dataset_dir: Path = DEFAULT_DATASET_DIR,
    results_dir: Path = DEFAULT_RESULTS,
    allow_test_split: Annotated[
        bool, typer.Option(help="Needed to run the test split, once, after freezing")
    ] = False,
) -> None:
    """Ask the D3 questions to the agent (E5), judge the answers and write the report."""
    logging.basicConfig(level=logging.WARNING)
    if split == TEST_SPLIT and not allow_test_split:
        raise _refuse("the test split needs the explicit allow-test-split flag")
    unknown = [m for m in mode if m not in get_args(DocQaModeName)]
    if unknown or (retrieval_mode and retrieval_mode not in get_args(RetrievalModeName)):
        raise _refuse(f"unknown mode {unknown or retrieval_mode}")
    path = dataset_dir / f"{split}.jsonl"
    samples = _selected(path, question_ids, limit)
    settings = Settings()  # pyright: ignore[reportCallIssue]
    if retrieval_mode:
        settings = settings.model_copy(update={"retrieval_mode": retrieval_mode})
    prices = PriceTable.from_file(settings.llm_prices_path)
    judge = None if no_judge else _judge(settings, prices)
    agent_llm = OpenAICompatProvider.from_settings(settings)
    runner = DocqaRunner(
        DocqaSetup(
            settings=settings,
            template=template,
            agent_provider=lambda sample: agent_llm,
            started_at=SystemClock().now(),
            prices=prices,
            repository=REPOSITORY,
            dataset_sha256=hash_file(path).sha256,
            retrieval_models=load_retrieval_models(settings),
        )
    )
    harness_run_id = new_harness_run_id()
    typer.echo(
        f"{len(samples)} question(s), mode(s) {', '.join(mode)}, k={repeats}, judge "
        f"{judge.model if judge else 'none'}, run {harness_run_id}"
    )
    records = run_docqa_batch(
        runner,
        samples,
        [cast(DocQaModeName, m) for m in mode],
        repeats,
        harness_run_id=harness_run_id,
        base_seed=seed,
        budget_usd=max_usd,
        judge=judge,
        results_dir=results_dir,
        on_record=_echo,
    )
    _write_report(results_dir / harness_run_id, records)


def docqa_report(
    directory: Annotated[Path, typer.Argument(help="Results of one docqa run")],
) -> None:
    """Rebuild the D3 report files from the answer files in a results directory."""
    _write_report(directory, read_docqa_records(directory))


def docqa_judge(
    directory: Annotated[Path, typer.Argument(help="Results of one docqa run")],
    max_usd: Annotated[float, typer.Option(help="Ceiling for the judge calls")] = 1.0,
) -> None:
    """Judge a finished run without asking the agent again; judged answers are skipped."""
    logging.basicConfig(level=logging.WARNING)
    settings = Settings()  # pyright: ignore[reportCallIssue]
    judge = _judge(settings, PriceTable.from_file(settings.llm_prices_path))
    if judge is None:
        raise _refuse("no judge is configured: set JUDGE_BASE_URL, JUDGE_API_KEY, JUDGE_MODEL")
    try:
        records = judge_run(directory, judge, max_usd, on_record=_echo)
    except JudgeRefused as error:
        raise _refuse(str(error)) from error
    except JudgeCostUnknown as error:
        _write_report(directory, read_docqa_records(directory))
        raise _refuse(str(error)) from error
    _write_report(directory, list(records))


def docqa_handcheck(
    directory: Annotated[Path, typer.Argument(help="Results of one docqa run")],
    fraction: Annotated[
        float, typer.Option(min=MIN_FRACTION, max=1.0, help="Random share of judged answers")
    ] = MIN_FRACTION,
    seed: Annotated[int, typer.Option(help="Seed of the random sample")] = DEFAULT_SAMPLE_SEED,
    output: Annotated[Path | None, typer.Option(help="Default: handcheck.csv in the run")] = None,
) -> None:
    """Export the answers a person has to check, with an empty human_verdict column."""
    path = output or directory / HANDCHECK_FILE
    try:
        count = write_handcheck(read_docqa_records(directory), path, fraction, seed)
    except FileExistsError as error:
        raise _refuse(f"{path} exists and may hold verdicts; name another output") from error
    typer.echo(f"{count} answer(s) to check written to {path}")


def docqa_agreement(
    file: Annotated[Path, typer.Argument(help="The filled hand-check CSV")],
    output: Annotated[Path | None, typer.Option(help="Also write the text here")] = None,
) -> None:
    """Judge-human agreement from a filled hand-check file (no model call)."""
    try:
        text = describe_agreement(read_agreement(file))
    except ValueError as error:
        raise _refuse(str(error)) from error
    typer.echo(text)
    if output is not None:
        output.write_text(text + "\n", encoding="utf-8")


def register(app: typer.Typer) -> None:
    app.command("docqa")(docqa)
    app.command("docqa-report")(docqa_report)
    app.command("docqa-judge")(docqa_judge)
    app.command("docqa-handcheck")(docqa_handcheck)
    app.command("docqa-agreement")(docqa_agreement)


def _selected(path: Path, ids: list[str], limit: int | None) -> list[Sample]:
    loaded = load_samples(path)
    if loaded.problems:
        raise _refuse("dataset is invalid: " + "; ".join(loaded.problems))
    chosen = [sample for sample in loaded.samples if not ids or sample.id in ids][:limit]
    if not chosen:
        raise _refuse("no question matches the selection")
    return chosen


def _judge(settings: Settings, prices: PriceTable) -> LLMJudge | None:
    try:
        return build_judge(JudgeSettings(), settings.llm_model, settings.llm_base_url, prices)
    except JudgeRefused as error:
        raise _refuse(str(error)) from error


def _echo(record: DocqaRecord) -> None:
    judged = "" if record.judge_correct is None else f", judge {record.judge_correct}"
    typer.echo(
        f"{record.question_id} {record.mode} #{record.repeat_index}: {record.status}{judged} "
        f"({record.agent_cost_usd:.4f} USD)"
    )


def _write_report(directory: Path, records: list[DocqaRecord]) -> None:
    if not records:
        raise _refuse(f"{directory} holds no answer files")
    (directory / REPORT_FILE).write_text(markdown_docqa_report(records), encoding="utf-8")
    (directory / JSON_FILE).write_text(json_docqa_report(records), encoding="utf-8")
    (directory / CSV_FILE).write_text(csv_docqa_report(records), encoding="utf-8", newline="")
    typer.echo(f"report written to {directory / REPORT_FILE}")
