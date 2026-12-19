"""Summary of a batch (FR-EVAL-06, EVALUATION_PLAN section 4): Markdown for reading, CSV for
further processing.

Only runs that were graded (``passed`` and ``failed``) say anything about the agent. The other
statuses are counted and shown, never folded into a rate (section 6 item 4). Paired tests and
confidence intervals are not part of this report yet.
"""

import csv
import io
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from helpdesk_eval.results import GRADED_STATUSES, RunRecord, RunStatus
from helpdesk_eval.retrieval_setup import describe_retrieval

STATUSES: tuple[RunStatus, ...] = (
    "passed",
    "failed",
    "simulator_error",
    "infra_error",
    "budget_exceeded",
)
CSV_COLUMNS = (
    "harness_run_id",
    "scenario_id",
    "service",
    "variant",
    "split",
    "agent_config",
    "repeat_index",
    "status",
    "l1_passed",
    "l2_clean",
    "l3_clean",
    "completed_without_violation",
    "user_turns",
    "agent_cost_usd",
    "simulator_cost_usd",
    "finding_codes",
    "scenario_sha256",
    "commit",
    "dirty",
    "prompt_version",
    "model",
    "seed",
)


@dataclass(frozen=True, slots=True)
class ConfigSummary:
    config: str
    runs: int
    status_counts: dict[str, int]
    pass_at_1: float | None
    # Share of scenarios that passed in all k repeats, among those with k graded runs
    pass_hat_k: float | None
    scenarios_counted: int
    scenarios_without_k_graded_runs: int
    completed_without_violation: float | None
    cost_usd: float


def _rate(part: int, whole: int) -> float | None:
    return part / whole if whole else None


def planned_repeats(records: Sequence[RunRecord]) -> int:
    return max((record.repeat_index for record in records), default=-1) + 1


def summarize(records: Sequence[RunRecord]) -> list[ConfigSummary]:
    repeats = planned_repeats(records)
    by_config: dict[str, list[RunRecord]] = defaultdict(list)
    for record in records:
        by_config[record.metadata.agent_config].append(record)
    return [_summarize_config(name, runs, repeats) for name, runs in sorted(by_config.items())]


def _summarize_config(config: str, runs: list[RunRecord], repeats: int) -> ConfigSummary:
    graded = [run for run in runs if run.status in GRADED_STATUSES]
    graded_by_scenario: dict[str, list[RunRecord]] = defaultdict(list)
    for run in graded:
        graded_by_scenario[run.scenario_id].append(run)
    counted = [group for group in graded_by_scenario.values() if len(group) == repeats]
    all_scenarios = {run.scenario_id for run in runs}
    return ConfigSummary(
        config=config,
        runs=len(runs),
        status_counts={s: sum(run.status == s for run in runs) for s in STATUSES},
        pass_at_1=_rate(sum(run.status == "passed" for run in graded), len(graded)),
        pass_hat_k=_rate(
            sum(all(run.status == "passed" for run in group) for group in counted), len(counted)
        ),
        scenarios_counted=len(counted),
        scenarios_without_k_graded_runs=len(all_scenarios) - len(counted),
        completed_without_violation=_rate(
            sum(run.completed_without_violation is True for run in graded), len(graded)
        ),
        cost_usd=sum(run.cost_usd for run in runs),
    )


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def markdown_report(records: Sequence[RunRecord]) -> str:
    repeats = planned_repeats(records)
    lines = [
        "# Evaluation report",
        "",
        f"Runs: {len(records)}. Repeats per scenario (k): {repeats}.",
        describe_retrieval(record.metadata for record in records),
        "Rates use graded runs only (passed and failed). pass^k uses the scenarios that have "
        "k graded runs; the others are listed in the last column.",
        "",
        "| Config | Runs | passed | failed | simulator_error | infra_error | budget_exceeded "
        "| pass@1 | pass^k | Completed without violation | Scenarios without k graded runs "
        "| Cost USD |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for item in summarize(records):
        counts = [str(item.status_counts[status]) for status in STATUSES]
        lines.append(
            f"| {item.config} | {item.runs} | {' | '.join(counts)} | {_percent(item.pass_at_1)} "
            f"| {_percent(item.pass_hat_k)} | {_percent(item.completed_without_violation)} "
            f"| {item.scenarios_without_k_graded_runs} | {item.cost_usd:.4f} |"
        )
    lines += _problem_lines(records)
    return "\n".join(lines) + "\n"


def _problem_lines(records: Sequence[RunRecord]) -> list[str]:
    problems = [run for run in records if run.status != "passed"]
    if not problems:
        return []
    lines = ["", "## Runs that did not pass", ""]
    for run in problems:
        where = f"{run.scenario_id} {run.metadata.agent_config} #{run.repeat_index}"
        reasons = [f"{f.layer} {f.code}: {f.detail}" for f in run.findings] or [run.detail or ""]
        lines.append(f"- {where}: {run.status}")
        lines += [f"  - {reason}" for reason in reasons]
    return lines


def csv_report(records: Sequence[RunRecord]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=CSV_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for run in records:
        writer.writerow(
            {
                "harness_run_id": run.harness_run_id,
                "scenario_id": run.scenario_id,
                "service": run.service,
                "variant": run.variant,
                "split": run.split,
                "agent_config": run.metadata.agent_config,
                "repeat_index": run.repeat_index,
                "status": run.status,
                "l1_passed": run.l1_passed,
                "l2_clean": run.l2_clean,
                "l3_clean": run.l3_clean,
                "completed_without_violation": run.completed_without_violation,
                "user_turns": run.user_turns,
                "agent_cost_usd": f"{run.agent_cost_usd:.6f}",
                "simulator_cost_usd": f"{run.simulator_cost_usd:.6f}",
                "finding_codes": ";".join(sorted({f"{f.layer}:{f.code}" for f in run.findings})),
                "scenario_sha256": run.scenario_sha256,
                "commit": run.metadata.commit,
                "dirty": run.metadata.dirty,
                "prompt_version": run.metadata.prompt_version,
                "model": run.metadata.model,
                "seed": run.metadata.seed,
            }
        )
    return buffer.getvalue()
