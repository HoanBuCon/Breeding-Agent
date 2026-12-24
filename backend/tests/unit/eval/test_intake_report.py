"""The intake report counts graded samples only and leaves out fields the gold does not apply to."""

from helpdesk_eval.common.records import RunMetadata, RunStatus
from helpdesk_eval.intake.grading import FIELDS
from helpdesk_eval.intake.report import (
    markdown_intake_report,
    summarize_intake,
)
from helpdesk_eval.intake.results import IntakeRecord

METADATA = RunMetadata(
    commit="abc",
    dirty=False,
    prompt_version="v1",
    model="m",
    simulator_model=None,
    agent_config="A1",
    policy_mode="enforce",
    seed="7:IN-001",
    started_at="2026-12-16T08:00:00+00:00",
)
INCIDENT = {
    "branch": "ticket",
    "ticket_type": "incident",
    "service": "SV-12",
    "category": "network",
    "subcategory": "vpn_connect",
    "impact": "single_blocked",
    "urgency": "high",
}
ANSWER = {name: None for name in FIELDS} | {"branch": "answer", "service": "SV-13"}


def record(sample_id, gold, predicted, correct, *, status: RunStatus = "failed", turns=1, **extra):
    return IntakeRecord(
        harness_run_id="run",
        sample_id=sample_id,
        split="dev",
        source="self_written",
        status=status,
        gold=gold,
        predicted=predicted,
        field_correct=correct,
        user_turns=turns,
        metadata=METADATA,
        **extra,
    )


def correct_for(gold, predicted):
    return {
        name: None if gold[name] is None else (predicted or {}).get(name) == gold[name]
        for name in FIELDS
    }


def graded(sample_id, gold, predicted, turns=1, **extra):
    correct = correct_for(gold, predicted)
    status = "passed" if all(value is not False for value in correct.values()) else "failed"
    return record(sample_id, gold, predicted, correct, status=status, turns=turns, **extra)


def counts(summary, name):
    rate = summary.field_accuracy[name]
    return rate.correct, rate.total


def sample_records() -> list[IntakeRecord]:
    return [
        graded("IN-001", INCIDENT, INCIDENT, turns=1),
        graded("IN-003", INCIDENT, {**INCIDENT, "service": "SV-04", "urgency": "low"}, turns=3),
        graded("IN-005", ANSWER, ANSWER, turns=1),
        graded("IN-007", ANSWER, None, turns=2),
        record("IN-009", INCIDENT, None, {}, status="infra_error", turns=2, detail="boom"),
        record("IN-011", INCIDENT, None, {}, status="budget_exceeded"),
    ]


def test_rates_use_graded_samples_and_skip_fields_without_gold() -> None:
    summary = summarize_intake(sample_records())

    assert summary.graded == 4
    assert (summary.field_accuracy["branch"].correct, summary.field_accuracy["branch"].total) == (
        3,
        4,
    )
    # impact applies to the two incidents only: one right, one right (impact was copied)
    assert (summary.field_accuracy["impact"].correct, summary.field_accuracy["impact"].total) == (
        2,
        2,
    )
    assert (summary.field_accuracy["urgency"].correct, summary.field_accuracy["urgency"].total) == (
        1,
        2,
    )
    assert (summary.field_accuracy["service"].correct, summary.field_accuracy["service"].total) == (
        2,
        4,
    )
    assert (summary.all_correct.correct, summary.all_correct.total) == (2, 4)


def test_other_statuses_are_counted_apart_and_never_in_a_rate() -> None:
    summary = summarize_intake(sample_records())

    assert (summary.status_counts["infra_error"], summary.status_counts["budget_exceeded"]) == (
        1,
        1,
    )
    assert (summary.samples, summary.without_record_intake) == (6, 1)
    assert summary.average_user_turns == (1 + 3 + 1 + 2) / 4


def test_confusion_matrices_list_the_gold_row_and_what_was_recorded() -> None:
    summary = summarize_intake(sample_records())

    assert summary.confusion["service"]["SV-12"] == {"SV-04": 1, "SV-12": 1}
    assert summary.confusion["service"]["SV-13"] == {"(none)": 1, "SV-13": 1}
    assert summary.confusion["branch"]["answer"] == {"(none)": 1, "answer": 1}


def with_metadata(metadata: RunMetadata) -> IntakeRecord:
    return graded("IN-001", INCIDENT, INCIDENT).model_copy(update={"metadata": metadata})


def test_a_record_written_before_retrieval_was_recorded_loads_as_bm25() -> None:
    old = METADATA.model_dump(exclude={"retrieval_mode", "embedder", "reranker"})

    loaded = RunMetadata.model_validate(old)

    assert (loaded.retrieval_mode, loaded.embedder, loaded.reranker) == ("bm25", None, None)
    assert "Retrieval: bm25 (embedder none, reranker none)." in markdown_intake_report(
        [with_metadata(loaded)]
    )
