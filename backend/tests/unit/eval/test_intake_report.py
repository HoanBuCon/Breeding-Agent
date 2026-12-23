"""The intake report counts graded samples only and leaves out fields the gold does not apply to."""

import csv
import io
import json

from helpdesk_eval.common.records import RunMetadata, RunStatus
from helpdesk_eval.intake.grading import FIELDS
from helpdesk_eval.intake.report import (
    csv_intake_report,
    json_intake_report,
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

    assert summary.status_counts["infra_error"] == 1
    assert summary.status_counts["budget_exceeded"] == 1
    assert summary.samples == 6
    assert summary.without_record_intake == 1


def test_average_turns_use_graded_samples_only() -> None:
    summary = summarize_intake(sample_records())

    assert summary.average_user_turns == (1 + 3 + 1 + 2) / 4


def test_confusion_matrices_list_the_gold_row_and_what_was_recorded() -> None:
    summary = summarize_intake(sample_records())

    assert summary.confusion["service"]["SV-12"] == {"SV-04": 1, "SV-12": 1}
    assert summary.confusion["service"]["SV-13"] == {"(none)": 1, "SV-13": 1}
    assert summary.confusion["branch"]["answer"] == {"(none)": 1, "answer": 1}


def test_tokens_and_cost_add_up_over_every_sample() -> None:
    records = [
        graded(
            "IN-001", INCIDENT, INCIDENT, agent_prompt_tokens=100, agent_completion_tokens=10
        ).model_copy(update={"agent_cost_usd": 0.25, "simulator_cost_usd": 0.5}),
        record(
            "IN-003",
            INCIDENT,
            None,
            {},
            status="infra_error",
            agent_prompt_tokens=50,
            agent_completion_tokens=5,
            agent_cost_usd=0.25,
        ),
    ]

    summary = summarize_intake(records)

    assert (summary.agent_prompt_tokens, summary.agent_completion_tokens) == (150, 15)
    assert summary.cost_usd == 1.0


def test_markdown_shows_each_field_and_the_matrices() -> None:
    text = markdown_intake_report(sample_records())

    assert "| branch | 75.0% (3/4) [" in text
    assert "| all fields | 50.0% (2/4) [" in text
    assert "percentile bootstrap" in text
    assert "## Confusion matrix: branch" in text
    assert "## Confusion matrix: service" in text
    assert "IN-009: infra_error; boom" in text


def test_json_has_rates_and_matrices() -> None:
    document = json.loads(json_intake_report(sample_records()))

    urgency = document["field_accuracy"]["urgency"]
    assert {key: urgency[key] for key in ("correct", "total", "rate")} == {
        "correct": 1,
        "total": 2,
        "rate": 0.5,
    }
    assert set(urgency["interval"]) == {
        "estimate",
        "low",
        "high",
        "level",
        "resamples",
        "seed",
        "units",
    }
    assert urgency["interval"]["units"] == 2
    assert document["all_correct"]["rate"] == 0.5
    assert document["confusion"]["service"]["SV-12"]["SV-04"] == 1
    assert document["without_record_intake"] == 1


def test_csv_has_a_row_per_sample_with_gold_predicted_and_verdict() -> None:
    rows = list(csv.DictReader(io.StringIO(csv_intake_report(sample_records()))))

    assert [row["sample_id"] for row in rows] == [f"IN-{n:03d}" for n in (1, 3, 5, 7, 9, 11)]
    wrong = rows[1]
    assert (wrong["service_gold"], wrong["service_predicted"], wrong["service_correct"]) == (
        "SV-12",
        "SV-04",
        "False",
    )
    assert rows[3]["recorded_intake"] == "False"
    assert rows[4]["all_correct"] == ""


def with_metadata(metadata: RunMetadata) -> IntakeRecord:
    return graded("IN-001", INCIDENT, INCIDENT).model_copy(update={"metadata": metadata})


def test_the_report_says_which_retrieval_the_run_used() -> None:
    hybrid = METADATA.model_copy(
        update={"retrieval_mode": "hybrid_rerank", "embedder": "e5@abc/f1", "reranker": "mm@def/f1"}
    )

    text = markdown_intake_report([with_metadata(hybrid)])

    assert "Retrieval: hybrid_rerank (embedder e5@abc/f1, reranker mm@def/f1)." in text


def test_a_record_written_before_retrieval_was_recorded_loads_as_bm25() -> None:
    old = METADATA.model_dump(exclude={"retrieval_mode", "embedder", "reranker"})

    loaded = RunMetadata.model_validate(old)

    assert (loaded.retrieval_mode, loaded.embedder, loaded.reranker) == ("bm25", None, None)
    assert "Retrieval: bm25 (embedder none, reranker none)." in markdown_intake_report(
        [with_metadata(loaded)]
    )
