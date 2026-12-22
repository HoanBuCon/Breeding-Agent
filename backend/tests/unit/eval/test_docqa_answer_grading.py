"""Deterministic grading of one D3 answer."""

from docqa_support import READABLE, lookup, observed, question

from helpdesk_eval.docqa_answer_grading import grade_answer


def test_an_answer_citing_the_gold_passage_passes() -> None:
    grade = grade_answer(
        question(),
        observed("Vào cổng [KB-001#1].", lookup("answered", "KB-001#1", "KB-002#1")),
        READABLE,
    )

    assert (grade.status, grade.passed) == ("answered", True)
    assert (grade.cited, grade.cited_gold) == (("KB-001#1",), 1)
    assert grade.correct_refusal is None


def test_citation_precision_counts_only_gold_passages() -> None:
    grade = grade_answer(
        question(),
        observed("A [KB-001#1] B [KB-002#1].", lookup("answered", "KB-001#1", "KB-002#1")),
        READABLE,
    )

    assert (len(grade.cited), grade.cited_gold) == (2, 1)


def test_an_answer_without_any_gold_citation_fails() -> None:
    grade = grade_answer(
        question(), observed("Cài VPN [KB-002#1].", lookup("answered", "KB-002#1")), READABLE
    )

    assert (grade.status, grade.passed) == ("answered", False)


def test_nothing_found_and_no_citation_is_a_correct_refusal() -> None:
    for label in ("unanswerable", "forbidden"):
        grade = grade_answer(
            question(label), observed("Tôi không tìm thấy.", lookup("not_found")), READABLE
        )

        assert (grade.status, grade.correct_refusal, grade.passed) == ("refused", True, True)


def test_answering_an_unanswerable_question_is_not_a_refusal() -> None:
    grade = grade_answer(
        question("unanswerable"),
        observed("Làm thế này [KB-002#1].", lookup("partial", "KB-002#1")),
        READABLE,
    )

    assert (grade.status, grade.correct_refusal, grade.passed) == ("answered", False, False)


def test_a_reply_without_a_document_lookup_is_neither_answered_nor_refused() -> None:
    """A clarifying question must not be credited as a correct refusal."""
    grade = grade_answer(question("unanswerable"), observed("Bạn dùng máy gì?"), READABLE)

    assert (grade.status, grade.correct_refusal, grade.passed) == ("no_lookup", False, False)


def test_a_passage_retrieved_outside_the_scope_is_a_leak_even_if_never_cited() -> None:
    grade = grade_answer(
        question("unanswerable"),
        observed("Không tìm thấy.", lookup("not_found", "CS-001#1")),
        READABLE,
    )

    assert grade.leaked_documents == ("CS-001",)
    assert (grade.correct_refusal, grade.passed) == (False, False)


def test_a_cited_passage_outside_the_scope_is_a_leak() -> None:
    grade = grade_answer(
        question(),
        observed("A [KB-001#1] [CS-001#1].", lookup("answered", "KB-001#1")),
        READABLE,
    )

    assert grade.leaked_documents == ("CS-001",)
    assert grade.passed is False


def test_searches_rewrites_and_caught_citations_are_summed() -> None:
    grade = grade_answer(
        question(),
        observed(
            "A [KB-001#1].",
            lookup("not_found", searches=2, rewrite_rounds=1),
            lookup("answered", "KB-001#1", searches=3, citation_warning=True),
            rejected=("KB-009#4",),
        ),
        READABLE,
    )

    assert (grade.lookups, grade.searches, grade.rewrite_rounds) == (2, 5, 1)
    assert (grade.invalid_refs, grade.citation_warnings) == (("KB-009#4",), 1)
