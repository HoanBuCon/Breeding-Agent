"""Paired comparison of two retrieval modes (D3) and the intervals of one retrieval report.

Hand-computed case: four answerable questions with one gold passage each. Mode A finds Q1 at
rank 1 and Q4 at rank 2 and misses Q2 and Q3: Recall@5 = 2/4, MRR = (1 + 0 + 0 + 1/2) / 4 =
0.375. Mode B finds Q1 at 1, Q2 at 2, Q3 at 5 and Q4 at 1: Recall@5 = 1, MRR = (1 + 1/2 + 1/5 +
1) / 4 = 0.675. Full recall differs on Q2 and Q3 only, both in favour of B: n = 2, p = 0.5.
"""

from typing import Any

import pytest
from eval_records import outcome
from eval_records import retrieval_report as report

from helpdesk_eval.common.uncertainty import BootstrapSettings
from helpdesk_eval.compare.comparison import ComparisonRefused, markdown_comparison
from helpdesk_eval.compare.retrieval import compare_retrieval
from helpdesk_eval.docqa.retrieval import RetrievalReport, render_markdown

SETTINGS = BootstrapSettings(seed=1, resamples=300)


def mode_a(**changes: Any) -> RetrievalReport:
    return report("bm25", {"Q1": 1, "Q2": None, "Q3": None, "Q4": 2}, **changes)


def mode_b(**changes: Any) -> RetrievalReport:
    return report("hybrid", {"Q1": 1, "Q2": 2, "Q3": 5, "Q4": 1}, **changes)


def named(items, name):
    return next(item for item in items if item.name == name)


def test_recall_and_mrr_differences_follow_the_hand_computed_values() -> None:
    comparison = compare_retrieval(mode_a(), mode_b(), SETTINGS)

    recall = named(comparison.differences, "Recall@5")
    assert (recall.rate_a, recall.rate_b) == (0.5, 1.0)
    mrr = named(comparison.differences, "MRR@10")
    assert (mrr.rate_a, mrr.rate_b) == (0.375, 0.675)
    assert mrr.difference.estimate == pytest.approx(0.3)
    assert comparison.paired_units == 4


def test_mcnemar_uses_questions_whose_every_gold_passage_is_in_the_top_5() -> None:
    (result,) = compare_retrieval(mode_a(), mode_b(), SETTINGS).mcnemar

    assert (result.table.both, result.table.only_a, result.table.only_b) == (2, 0, 2)
    assert result.p_value == pytest.approx(0.5)


def test_the_labels_are_the_modes() -> None:
    comparison = compare_retrieval(mode_a(), mode_b(), SETTINGS)

    assert (comparison.label_a, comparison.label_b) == ("bm25", "hybrid")


def test_questions_that_are_not_answerable_are_not_paired() -> None:
    extra = outcome("Q9", None, label="unanswerable")
    base = mode_a()
    with_extra = base.model_copy(update={"outcomes": (*base.outcomes, extra)})

    assert compare_retrieval(with_extra, mode_b(), SETTINGS).paired_units == 4


def test_a_question_in_one_report_only_is_dropped_and_named() -> None:
    comparison = compare_retrieval(
        mode_a(), report("hybrid", {"Q1": 1, "Q2": 2, "Q3": 5, "Q5": 1}), SETTINGS
    )

    assert comparison.paired_units == 3
    assert {(unit.id, unit.reason) for unit in comparison.dropped} == {
        ("Q4", "absent from B"),
        ("Q5", "absent from A"),
    }


def test_a_skipped_report_is_refused() -> None:
    skipped = RetrievalReport(split="dev", mode="hybrid", status="skipped", skipped_reason="x")

    with pytest.raises(ComparisonRefused, match="skipped"):
        compare_retrieval(mode_a(), skipped, SETTINGS)


def test_different_dataset_hashes_are_refused() -> None:
    with pytest.raises(ComparisonRefused, match="dataset"):
        compare_retrieval(mode_a(), mode_b(dataset_sha256="other"), SETTINGS)


def test_different_splits_are_refused() -> None:
    with pytest.raises(ComparisonRefused, match="split"):
        compare_retrieval(mode_a(), mode_b(split="test"), SETTINGS)


def test_a_missing_dataset_hash_is_noted() -> None:
    comparison = compare_retrieval(mode_a(dataset_sha256=None), mode_b(), SETTINGS)

    assert any("hash" in note for note in comparison.notes)


def test_the_embedder_is_noted_when_it_differs() -> None:
    comparison = compare_retrieval(mode_a(), mode_b(embedder="e5"), SETTINGS)

    assert any("embedder differs" in note for note in comparison.notes)


def test_the_text_leaves_the_verdict_open_when_the_difference_may_be_zero() -> None:
    text = markdown_comparison(compare_retrieval(mode_a(), mode_b(), SETTINGS))

    assert "không kết luận được" in text


def test_a_single_report_carries_an_interval_for_each_metric() -> None:
    single = mode_b()

    assert single.recall_at_5_interval is not None
    assert (single.recall_at_5_interval.low, single.recall_at_5_interval.high) == (1.0, 1.0)
    assert single.mrr_at_10_interval is not None
    assert single.mrr_at_10_interval.estimate == pytest.approx(0.675)
    assert "| Recall@5 | 1.000 [1.000, 1.000] |" in render_markdown(single)


def test_a_report_written_before_the_intervals_existed_still_loads() -> None:
    old = mode_b().model_dump(mode="json", exclude={"recall_at_5_interval", "mrr_at_10_interval"})

    loaded = RetrievalReport.model_validate(old)

    assert loaded.recall_at_5_interval is None
