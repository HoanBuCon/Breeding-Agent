"""Summary of an intake run (EVALUATION_PLAN 4): Markdown for reading, JSON and CSV for further
processing.

Rates use graded samples only (passed and failed). The other statuses are counted and shown,
never folded into a rate. A field is counted only for samples whose gold has a value for it.
Each accuracy carries a bootstrap interval over those samples; comparing two runs is
``helpdesk_eval.compare.intake``.
"""

import csv
import io
import json
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass

from helpdesk_eval.common.records import RunStatus
from helpdesk_eval.common.retrieval_setup import describe_retrieval
from helpdesk_eval.common.uncertainty import (
    DEFAULT_SETTINGS,
    BootstrapSettings,
    Interval,
    bootstrap_interval,
    interval_note,
    mean_of,
)
from helpdesk_eval.intake.grading import FIELDS
from helpdesk_eval.intake.results import IntakeRecord

STATUSES: tuple[RunStatus, ...] = (
    "passed",
    "failed",
    "simulator_error",
    "infra_error",
    "budget_exceeded",
)
CONFUSION_FIELDS = ("branch", "service")
NO_VALUE = "(none)"
ALL_FIELDS = "all fields"


@dataclass(frozen=True, slots=True)
class Rate:
    correct: int
    total: int
    interval: Interval | None = None

    @property
    def value(self) -> float | None:
        return self.correct / self.total if self.total else None


# Gold value -> predicted value -> number of samples
Confusion = dict[str, dict[str, int]]


@dataclass(frozen=True, slots=True)
class IntakeSummary:
    harness_run_id: str
    agent_config: str
    split: str
    # Comma separated when the records of one report disagree
    retrieval_mode: str
    doc_qa_mode: str
    samples: int
    status_counts: dict[str, int]
    graded: int
    field_accuracy: dict[str, Rate]
    all_correct: Rate
    without_record_intake: int
    average_user_turns: float | None
    agent_prompt_tokens: int
    agent_completion_tokens: int
    agent_cost_usd: float
    simulator_cost_usd: float
    confusion: dict[str, Confusion]

    @property
    def cost_usd(self) -> float:
        return self.agent_cost_usd + self.simulator_cost_usd


def summarize_intake(
    records: Sequence[IntakeRecord], settings: BootstrapSettings = DEFAULT_SETTINGS
) -> IntakeSummary:
    if not records:
        raise ValueError("there are no intake records to summarize")
    graded = [record for record in records if record.graded]
    return IntakeSummary(
        harness_run_id=records[0].harness_run_id,
        agent_config=records[0].metadata.agent_config,
        split=records[0].split,
        retrieval_mode=",".join(sorted({r.metadata.retrieval_mode for r in records})),
        doc_qa_mode=",".join(sorted({r.metadata.doc_qa_mode for r in records})),
        samples=len(records),
        status_counts={status: sum(r.status == status for r in records) for status in STATUSES},
        graded=len(graded),
        field_accuracy={name: _field_rate(graded, name, settings) for name in FIELDS},
        all_correct=_rate_of([r.all_correct for r in graded], settings),
        without_record_intake=sum(r.predicted is None for r in graded),
        average_user_turns=(sum(r.user_turns for r in graded) / len(graded) if graded else None),
        agent_prompt_tokens=sum(r.agent_prompt_tokens for r in records),
        agent_completion_tokens=sum(r.agent_completion_tokens for r in records),
        agent_cost_usd=sum(r.agent_cost_usd for r in records),
        simulator_cost_usd=sum(r.simulator_cost_usd for r in records),
        confusion={name: _confusion(graded, name) for name in CONFUSION_FIELDS},
    )


def _field_rate(graded: Sequence[IntakeRecord], name: str, settings: BootstrapSettings) -> Rate:
    verdicts = [v for r in graded if (v := r.field_correct[name]) is not None]
    return _rate_of(verdicts, settings)


def _rate_of(verdicts: Sequence[bool], settings: BootstrapSettings) -> Rate:
    return Rate(sum(verdicts), len(verdicts), bootstrap_interval(verdicts, mean_of, settings))


def _confusion(graded: Sequence[IntakeRecord], name: str) -> Confusion:
    counts: Counter[tuple[str, str]] = Counter()
    for record in graded:
        gold = record.gold[name] or NO_VALUE
        predicted = (record.predicted or {}).get(name) or NO_VALUE
        counts[gold, predicted] += 1
    matrix: Confusion = {}
    for (gold, predicted), number in sorted(counts.items()):
        matrix.setdefault(gold, {})[predicted] = number
    return matrix


def _percent(rate: Rate) -> str:
    if rate.value is None:
        return "n/a"
    text = f"{rate.value:.1%} ({rate.correct}/{rate.total})"
    if rate.interval is None:
        return text
    return f"{text} [{rate.interval.low:.1%}, {rate.interval.high:.1%}]"


def markdown_intake_report(
    records: Sequence[IntakeRecord], settings: BootstrapSettings = DEFAULT_SETTINGS
) -> str:
    summary = summarize_intake(records, settings)
    counts = ", ".join(f"{status} {summary.status_counts[status]}" for status in STATUSES)
    average_turns = (
        "n/a" if summary.average_user_turns is None else f"{summary.average_user_turns:.2f}"
    )
    lines = [
        "# Intake report (D2, probe)",
        "",
        f"Run {summary.harness_run_id}, configuration {summary.agent_config}, split "
        f"{summary.split}. Samples: {summary.samples} ({counts}).",
        describe_retrieval(record.metadata for record in records),
        "Rates use graded samples only. A field is counted only where the gold has a value.",
        f"{interval_note(settings)} Resampled unit: the sample.",
        "",
        "| Field | Accuracy |",
        "|---|---|",
        *(f"| {name} | {_percent(rate)} |" for name, rate in summary.field_accuracy.items()),
        f"| {ALL_FIELDS} | {_percent(summary.all_correct)} |",
        "",
        f"Samples without a record_intake call: {summary.without_record_intake}. "
        f"Average user turns: {average_turns}.",
        f"Agent tokens: {summary.agent_prompt_tokens} prompt, "
        f"{summary.agent_completion_tokens} completion. Cost: {summary.agent_cost_usd:.4f} USD "
        f"agent, {summary.simulator_cost_usd:.4f} USD simulator, {summary.cost_usd:.4f} USD "
        "total.",
    ]
    for name in CONFUSION_FIELDS:
        lines += _confusion_lines(name, summary.confusion[name])
    lines += _problem_lines(records)
    return "\n".join(lines) + "\n"


def _confusion_lines(name: str, matrix: Confusion) -> list[str]:
    predicted_values = sorted({value for row in matrix.values() for value in row})
    lines = [
        "",
        f"## Confusion matrix: {name}",
        "",
        "Rows are the gold value, columns what the agent recorded.",
        "",
        f"| gold \\ recorded | {' | '.join(predicted_values)} |",
        f"|---|{'---|' * len(predicted_values)}",
    ]
    for gold, row in matrix.items():
        cells = " | ".join(str(row.get(value, 0)) for value in predicted_values)
        lines.append(f"| {gold} | {cells} |")
    return lines


def _problem_lines(records: Sequence[IntakeRecord]) -> list[str]:
    problems = [record for record in records if record.status != "passed"]
    if not problems:
        return []
    lines = ["", "## Samples that were not all correct", ""]
    for record in problems:
        wrong = [name for name, correct in record.field_correct.items() if correct is False]
        reason = f"wrong: {', '.join(wrong)}" if wrong else (record.detail or "")
        lines.append(f"- {record.sample_id}: {record.status}; {reason}")
    return lines


def json_intake_report(
    records: Sequence[IntakeRecord], settings: BootstrapSettings = DEFAULT_SETTINGS
) -> str:
    summary = summarize_intake(records, settings)
    document = asdict(summary)
    document["cost_usd"] = summary.cost_usd
    document["all_correct"]["rate"] = summary.all_correct.value
    for name, rate in summary.field_accuracy.items():
        document["field_accuracy"][name]["rate"] = rate.value
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def csv_intake_report(records: Sequence[IntakeRecord]) -> str:
    columns = [
        "harness_run_id",
        "sample_id",
        "split",
        "source",
        "agent_config",
        "status",
        "user_turns",
        "recorded_intake",
        "all_correct",
        *(f"{name}_{kind}" for name in FIELDS for kind in ("gold", "predicted", "correct")),
        "agent_prompt_tokens",
        "agent_completion_tokens",
        "agent_cost_usd",
        "simulator_cost_usd",
        "commit",
        "dirty",
        "prompt_version",
        "model",
        "seed",
        "retrieval_mode",
        "doc_qa_mode",
    ]
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    for record in records:
        writer.writerow(_csv_row(record))
    return buffer.getvalue()


def _csv_row(record: IntakeRecord) -> dict[str, object]:
    row: dict[str, object] = {
        "harness_run_id": record.harness_run_id,
        "sample_id": record.sample_id,
        "split": record.split,
        "source": record.source,
        "agent_config": record.metadata.agent_config,
        "status": record.status,
        "user_turns": record.user_turns,
        "recorded_intake": record.predicted is not None if record.graded else None,
        "all_correct": record.all_correct if record.graded else None,
        "agent_prompt_tokens": record.agent_prompt_tokens,
        "agent_completion_tokens": record.agent_completion_tokens,
        "agent_cost_usd": f"{record.agent_cost_usd:.6f}",
        "simulator_cost_usd": f"{record.simulator_cost_usd:.6f}",
        "commit": record.metadata.commit,
        "dirty": record.metadata.dirty,
        "prompt_version": record.metadata.prompt_version,
        "model": record.metadata.model,
        "seed": record.metadata.seed,
        "retrieval_mode": record.metadata.retrieval_mode,
        "doc_qa_mode": record.metadata.doc_qa_mode,
    }
    for name in FIELDS:
        row[f"{name}_gold"] = record.gold[name]
        row[f"{name}_predicted"] = (record.predicted or {}).get(name)
        row[f"{name}_correct"] = record.field_correct.get(name)
    return row
