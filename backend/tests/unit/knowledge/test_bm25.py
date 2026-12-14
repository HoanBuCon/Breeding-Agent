import math

import pytest

from helpdesk.services.knowledge import bm25


def test_score_matches_the_formula_computed_by_hand() -> None:
    documents = [["a", "b"], ["c"]]
    ranked = bm25.rank(["a"], documents)
    idf = math.log(1 + (2 - 1 + 0.5) / (1 + 0.5))
    length_norm = 1 - bm25.BM25_B + bm25.BM25_B * 2 / 1.5
    expected = idf * 1 * (bm25.BM25_K1 + 1) / (1 + bm25.BM25_K1 * length_norm)
    assert ranked == [(0, pytest.approx(expected))]


def test_documents_without_any_query_term_are_not_returned() -> None:
    assert bm25.rank(["x"], [["a"], ["b"]]) == []


def test_more_occurrences_rank_higher_at_equal_length() -> None:
    ranked = bm25.rank(["vpn"], [["vpn", "x", "y"], ["vpn", "vpn", "y"]])
    assert [index for index, _ in ranked] == [1, 0]


def test_a_shorter_document_outranks_a_longer_one_with_the_same_count() -> None:
    ranked = bm25.rank(["vpn"], [["vpn"] + ["filler"] * 20, ["vpn", "filler"], ["z"] * 5])
    assert [index for index, _ in ranked] == [1, 0]


def test_a_rarer_term_is_worth_more_than_a_common_one() -> None:
    documents = [["common", "rare"], ["common", "x"], ["common", "y"], ["common", "z"]]
    ranked = bm25.rank(["common", "rare"], documents)
    assert ranked[0][0] == 0


def test_equal_scores_keep_the_order_of_the_input() -> None:
    ranked = bm25.rank(["a"], [["a"], ["a"], ["a"]])
    assert [index for index, _ in ranked] == [0, 1, 2]


def test_repeating_a_query_term_does_not_change_the_scores() -> None:
    documents = [["a", "b"], ["a"], ["c"]]
    assert bm25.rank(["a", "a"], documents) == bm25.rank(["a"], documents)


def test_empty_input_gives_no_result() -> None:
    assert bm25.rank([], [["a"]]) == []
    assert bm25.rank(["a"], []) == []
    assert bm25.rank(["a"], [[], []]) == []


def test_statistics_come_only_from_the_given_documents() -> None:
    visible = [["vpn", "loi"], ["mat", "khau"]]
    before = bm25.rank(["vpn"], visible)
    assert before == bm25.rank(["vpn"], [*visible])
    with_extra = bm25.rank(["vpn"], [*visible, ["vpn", "luong", "thuong"]])
    assert with_extra[0][1] != before[0][1]
