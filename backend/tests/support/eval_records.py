"""Fabricated result records for the report and comparison tests."""

from collections.abc import Mapping
from typing import Any

from helpdesk_eval.common.records import RunMetadata, RunStatus
from helpdesk_eval.docqa.retrieval import QuestionOutcome, RetrievalReport, summarize
from helpdesk_eval.intake.grading import FIELDS
from helpdesk_eval.intake.results import IntakeRecord
from helpdesk_eval.scenarios.results import RunRecord


def metadata(agent_config: str = "A1", **changes) -> RunMetadata:
    values = {
        "commit": "abc",
        "dirty": False,
        "prompt_version": "v1",
        "model": "m",
        "simulator_model": None,
        "agent_config": agent_config,
        "policy_mode": "enforce",
        "seed": "7",
        "started_at": "2026-12-21T08:00:00+00:00",
    }
    return RunMetadata(**(values | changes))


def run_record(
    scenario_id: str,
    repeat_index: int,
    status: RunStatus,
    *,
    config: str = "A1",
    run_id: str = "run-a",
    split: str = "dev",
    sha: str = "sha",
    **metadata_changes: Any,
) -> RunRecord:
    graded = status in ("passed", "failed")
    return RunRecord(
        harness_run_id=run_id,
        scenario_id=scenario_id,
        scenario_sha256=sha,
        split=split,
        service="SV-01",
        variant="a",
        repeat_index=repeat_index,
        status=status,
        l1_passed=status == "passed" if graded else None,
        completed_without_violation=status == "passed" if graded else None,
        metadata=metadata(config, **metadata_changes),
    )


def scenario_runs(scenario_id: str, outcomes: str, **options) -> list[RunRecord]:
    """``outcomes`` is one letter per repeat: p passed, f failed, i infra_error."""
    status: dict[str, RunStatus] = {"p": "passed", "f": "failed", "i": "infra_error"}
    return [
        run_record(scenario_id, index, status[letter], **options)
        for index, letter in enumerate(outcomes)
    ]


def intake_record(
    sample_id: str,
    correct: Mapping[str, bool | None],
    *,
    run_id: str = "intake-a",
    split: str = "dev",
    dataset_sha256: str | None = "data",
    status: RunStatus | None = None,
    config: str = "A1",
    gold_service: str = "SV-12",
) -> IntakeRecord:
    verdicts = {name: correct.get(name) for name in FIELDS}
    graded = status is None or status in ("passed", "failed")
    if status is None:
        status = "passed" if all(v is not False for v in verdicts.values()) else "failed"
    return IntakeRecord(
        harness_run_id=run_id,
        dataset_sha256=dataset_sha256,
        sample_id=sample_id,
        split=split,
        source="self_written",
        status=status,
        gold={name: ("x" if name != "service" else gold_service) for name in FIELDS},
        predicted={name: "x" for name in FIELDS},
        field_correct=verdicts if graded else {},
        metadata=metadata(config),
    )


def outcome(question: str, rank: int | None, label: str = "answerable") -> QuestionOutcome:
    found = 1 if rank is not None and rank <= 5 else 0
    return QuestionOutcome(
        id=question,
        label=label,  # pyright: ignore[reportArgumentType]
        gold_total=1,
        gold_found_in_top_5=found,
        first_gold_rank=rank,
        leaked_documents=(),
        forbidden_gold_returned=False,
        latency_ms=1.0,
    )


def retrieval_report(mode: str, ranks: dict[str, int | None], **changes: Any) -> RetrievalReport:
    outcomes = [outcome(question, rank) for question, rank in ranks.items()]
    made = summarize("dev", mode, outcomes)  # pyright: ignore[reportArgumentType]
    return made.model_copy(update={"dataset_sha256": "data"} | changes)
