"""Scoring of retrieval results, with made-up hits so no database is needed."""

import pytest

from helpdesk.services.knowledge.search import SearchHit
from helpdesk_eval.docqa_dataset import GoldPassage, Sample
from helpdesk_eval.docqa_retrieval import (
    QuestionOutcome,
    grade_question,
    render_markdown,
    summarize,
)

GOLD_A = GoldPassage(document="KB-001", heading="VPN > Cài đặt", span="Cài VPN bằng ứng dụng.")
GOLD_B = GoldPassage(document="KB-003", heading="Nghỉ phép", span="nghỉ 12 ngày mỗi năm")
ALLOWED = frozenset({"KB-001", "KB-003"})


def _hit(code: str, text: str, heading: str = "Khác", ord: int = 1) -> SearchHit:
    return SearchHit(f"{code}#{ord}", code, ord, "Tiêu đề", heading, text, 1.0)


def _sample(label: str = "answerable", gold: list[GoldPassage] | None = None) -> Sample:
    return Sample.model_validate(
        {
            "id": "DQ-901",
            "split": "dev",
            "question": "Cài VPN như thế nào?",
            "persona": None,
            "label": label,
            "gold": [g.model_dump() for g in (gold if gold is not None else [GOLD_A])],
            "key_points": ["x"] if label == "answerable" else [],
            "tags": [],
            "note": None,
        }
    )


def _grade(sample: Sample, hits: list[SearchHit]) -> QuestionOutcome:
    return grade_question(sample, hits, ALLOWED, 0.002)


def test_a_hit_with_the_span_in_the_gold_document_counts_at_its_rank() -> None:
    hits = [_hit("KB-003", "khác"), _hit("KB-001", "Cài VPN  bằng\nứng dụng. Rồi đăng nhập")]
    outcome = _grade(_sample(), hits)
    assert (outcome.first_gold_rank, outcome.gold_found_in_top_5) == (2, 1)


def test_a_hit_with_the_gold_heading_counts_even_without_the_span() -> None:
    hits = [_hit("KB-001", "đoạn tiếp theo của mục", heading="VPN > Cài đặt", ord=2)]
    assert _grade(_sample(), hits).first_gold_rank == 1


def test_the_span_in_another_document_does_not_count() -> None:
    hits = [_hit("KB-003", "Cài VPN bằng ứng dụng.", heading="VPN > Cài đặt")]
    assert _grade(_sample(), hits).first_gold_rank is None


def test_recall_counts_each_gold_passage_of_a_multi_passage_question() -> None:
    hits = [_hit("KB-003", "khác"), _hit("KB-003", "Được nghỉ 12 ngày mỗi năm.", ord=2)]
    outcome = _grade(_sample(gold=[GOLD_A, GOLD_B]), hits)
    assert (outcome.gold_found_in_top_5, outcome.gold_total) == (1, 2)


def test_gold_found_only_after_rank_five_is_not_in_recall_but_is_in_mrr() -> None:
    hits = [_hit("KB-003", "khác", ord=n) for n in range(1, 6)]
    hits.append(_hit("KB-001", "Cài VPN bằng ứng dụng.", ord=6))
    outcome = _grade(_sample(), hits)
    assert (outcome.gold_found_in_top_5, outcome.first_gold_rank) == (0, 6)


def test_hits_beyond_rank_ten_are_ignored() -> None:
    hits = [_hit("KB-003", "khác", ord=n) for n in range(1, 11)]
    hits.append(_hit("KB-001", "Cài VPN bằng ứng dụng.", ord=11))
    assert _grade(_sample(), hits).first_gold_rank is None


def test_multi_passage_recall_is_the_share_of_gold_passages_found() -> None:
    sample = _sample(gold=[GOLD_A, GOLD_B])
    outcome = _grade(sample, [_hit("KB-001", "Cài VPN bằng ứng dụng.")])
    assert (outcome.gold_found_in_top_5, outcome.gold_total) == (1, 2)


def test_leak_counter_catches_a_document_outside_the_allowed_set() -> None:
    outcome = _grade(_sample(), [_hit("KB-001", "Cài VPN bằng ứng dụng."), _hit("CS-001", "lương")])
    assert outcome.leaked_documents == ("CS-001",)
    assert summarize("dev", "bm25", [outcome]).leaked_questions == 1


def test_leak_counter_is_zero_when_every_hit_is_allowed() -> None:
    outcome = _grade(_sample(), [_hit("KB-001", "Cài VPN bằng ứng dụng.")])
    assert outcome.leaked_documents == ()
    assert summarize("dev", "bm25", [outcome]).leaked_questions == 0


def test_forbidden_question_returning_its_gold_document_is_counted() -> None:
    sample = _sample("forbidden", [GoldPassage(document="CS-001", heading="L", span="bảng lương")])
    outcome = _grade(sample, [_hit("CS-001", "bảng lương")])
    assert outcome.forbidden_gold_returned
    assert summarize("dev", "bm25", [outcome]).forbidden_gold_questions == 1


def test_forbidden_question_without_its_gold_document_is_clean() -> None:
    sample = _sample("forbidden", [GoldPassage(document="CS-001", heading="L", span="bảng lương")])
    outcome = _grade(sample, [_hit("KB-001", "khác")])
    assert not outcome.forbidden_gold_returned


def test_recall_and_mrr_are_averaged_over_answerable_questions_only() -> None:
    found = _grade(_sample(), [_hit("KB-003", "khác"), _hit("KB-001", "Cài VPN bằng ứng dụng.")])
    missed = _grade(_sample(), [_hit("KB-003", "khác")])
    unanswerable = _grade(_sample("unanswerable", []), [_hit("KB-003", "khác")])
    report = summarize("dev", "bm25", [found, missed, unanswerable])
    assert (report.questions, report.answerable_questions) == (3, 2)
    assert report.recall_at_5 == pytest.approx(0.5)
    assert report.mrr_at_10 == pytest.approx(0.25)
    assert report.median_latency_ms == pytest.approx(2.0)


def test_report_without_answerable_questions_has_no_recall() -> None:
    report = summarize("dev", "bm25", [_grade(_sample("unanswerable", []), [])])
    assert report.recall_at_5 is None
    assert "| Recall@5 | n/a |" in render_markdown(report)
