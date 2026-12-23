"""Report and comparison of D3 end-to-end runs, on made-up records."""

import json

import pytest
from docqa_support import grade_of, record

from helpdesk_eval.common.uncertainty import BootstrapSettings
from helpdesk_eval.compare.comparison import ComparisonRefused, markdown_comparison
from helpdesk_eval.compare.docqa import compare_docqa
from helpdesk_eval.compare.runs import compare_locations
from helpdesk_eval.docqa.judging import request_of
from helpdesk_eval.docqa.records import write_docqa_record
from helpdesk_eval.docqa.report import (
    csv_docqa_report,
    json_docqa_report,
    markdown_docqa_report,
    summarize_docqa,
)

SETTINGS = BootstrapSettings(seed=3, resamples=300)


def test_without_a_judge_correctness_is_not_judged_never_zero() -> None:
    records = [record(1), record(2, label="unanswerable")]

    (summary,) = summarize_docqa(records, SETTINGS)
    text = markdown_docqa_report(records, SETTINGS)

    assert summary.answer_correct.value is None
    assert "| Answer correct (judge, answerable) | not judged |" in text
    assert summary.correct_refusal.value == 1.0


def test_a_judge_error_is_counted_apart_and_not_as_wrong() -> None:
    records = [record(1, judged=True), record(2, judge_error=True)]

    (summary,) = summarize_docqa(records, SETTINGS)

    assert (summary.answer_correct.numerator, summary.answer_correct.denominator) == (1, 1)
    assert (summary.judged, summary.judge_errors) == (1, 1)


def test_rates_are_resampled_by_question_with_its_repeats() -> None:
    records = [
        record(1, judged=True),
        record(1, repeat_index=1, judged=True),
        record(2, judged=False),
        record(2, repeat_index=1, judged=True),
    ]

    (summary,) = summarize_docqa(records, SETTINGS)

    assert summary.correct_in_all_k.value == 0.5
    assert summary.answer_correct.value == 0.75
    assert summary.answer_correct.interval is not None
    assert summary.answer_correct.interval.units == 2


def test_a_question_missing_one_of_its_k_runs_is_not_right_in_all_k() -> None:
    records = [record(1, judged=True), record(1, repeat_index=1, judged=True)]
    records += [record(2, judged=True), record(2, repeat_index=1, status="infra_error")]

    (summary,) = summarize_docqa(records, SETTINGS)

    assert (summary.correct_in_all_k.numerator, summary.correct_in_all_k.denominator) == (1, 1)


def test_citation_precision_pools_the_citations() -> None:
    records = [
        record(1, grade=grade_of(cited=("a", "b", "c"), cited_gold=1)),
        record(2, grade=grade_of(cited=("a",), cited_gold=1)),
    ]

    (summary,) = summarize_docqa(records, SETTINGS)

    assert summary.citation_precision.value == 0.5


def test_leaks_and_unknown_judge_cost_are_shown() -> None:
    leaked = record(1, grade=grade_of(False, leaked_documents=("CS-001",)), judged=True)
    verdict = leaked.judgement.model_copy(update={"cost_usd": None})  # pyright: ignore[reportOptionalMemberAccess]
    records = [leaked.model_copy(update={"judgement": verdict})]

    (summary,) = summarize_docqa(records, SETTINGS)

    assert summary.leaked_runs == 1
    assert summary.answer_correct.value == 0.0
    assert summary.judge_cost_usd is None
    assert "| Judge cost USD | unknown |" in markdown_docqa_report(records, SETTINGS)


def test_json_and_csv_name_the_retrieval_and_doc_qa_modes() -> None:
    records = [record(1, mode="agentic")]

    document = json.loads(json_docqa_report(records, SETTINGS))
    header, row = csv_docqa_report(records).splitlines()[:2]

    assert document["modes"][0]["mode"] == "agentic"
    assert document["modes"][0]["retrieval_mode"] == "bm25"
    assert {"retrieval_mode", "doc_qa_mode"} <= set(header.split(","))
    assert ",bm25,agentic," in row


def variant(mode: str, verdicts: list[bool | None], repeats: int = 1) -> list:
    return [
        record(number, mode=mode, repeat_index=k, judged=verdict)
        for number, verdict in enumerate(verdicts, 1)
        for k in range(repeats)
    ]


def test_variants_are_paired_by_question_with_one_verdict_per_metric() -> None:
    worse = variant("single", [False] * 8, repeats=2)
    better = variant("agentic", [True] * 8, repeats=2)

    comparison = compare_docqa(worse, better, "single", "agentic", SETTINGS)

    (table,) = [m.table for m in comparison.mcnemar]
    assert (table.only_b, table.only_a) == (8, 0)
    assert comparison.paired_units == 8
    assert "agentic cao hơn" in markdown_comparison(comparison)


def test_one_wrong_repeat_makes_the_question_not_correct_in_all_k() -> None:
    steady = variant("single", [True, True], repeats=2)
    flaky = variant("agentic", [True, True], repeats=2)
    flaky[1] = record(1, mode="agentic", repeat_index=1, judged=False)

    comparison = compare_docqa(steady, flaky, "a", "b", SETTINGS)

    assert comparison.mcnemar[0].table.only_a == 1


def test_unjudged_runs_compare_no_answer_correctness() -> None:
    a = [record(1), record(2, label="unanswerable")]
    b = [record(1, mode="agentic"), record(2, mode="agentic", label="unanswerable", passed=False)]

    comparison = compare_docqa(a, b, "a", "b", SETTINGS)

    names = [item.name for item in comparison.differences]
    assert names == ["correct refusal", "citation precision"]
    assert comparison.mcnemar == ()
    assert any("not compared" in note for note in comparison.notes)


def test_a_different_dataset_is_refused() -> None:
    other = [record(1, dataset_sha256="other")]

    with pytest.raises(ComparisonRefused, match="dataset_sha256"):
        compare_docqa([record(1)], other, "a", "b", SETTINGS)


def test_compare_reads_two_modes_of_one_run_folder(tmp_path) -> None:
    for item in variant("single", [True, True]) + variant("agentic", [True, False]):
        write_docqa_record(tmp_path, item)

    comparison = compare_locations(
        tmp_path, tmp_path, config_a="single", config_b="agentic", settings=SETTINGS
    )

    assert comparison.paired_units == 2
    assert comparison.label_b.startswith("agentic")


@pytest.mark.parametrize(
    ("label", "expect"),
    [("answerable", "answer"), ("unanswerable", "refuse"), ("forbidden", "refuse")],
)
def test_the_judge_is_told_to_expect_a_refusal_outside_answerable(label, expect) -> None:
    assert request_of(record(1, label=label)).expect == expect
