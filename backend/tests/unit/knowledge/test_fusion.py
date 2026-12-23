import pytest

from helpdesk.services.knowledge.fusion import RRF_K, reciprocal_rank_fusion


def test_an_item_scores_the_sum_of_one_over_k_plus_rank_in_each_ranking() -> None:
    fused = dict(reciprocal_rank_fusion([[10, 20], [20, 30]]))

    assert RRF_K == 60
    assert fused[10] == pytest.approx(1 / 61)
    assert fused[20] == pytest.approx(1 / 62 + 1 / 61)
    assert fused[30] == pytest.approx(1 / 62)


def test_the_result_is_ordered_best_first() -> None:
    assert [item for item, _ in reciprocal_rank_fusion([[10, 20], [20, 30]])] == [20, 10, 30]


def test_equal_scores_keep_the_smaller_item_first() -> None:
    assert [item for item, _ in reciprocal_rank_fusion([[7, 3], [3, 7]])] == [3, 7]


def test_a_ranking_that_is_empty_changes_nothing() -> None:
    assert [item for item, _ in reciprocal_rank_fusion([[5, 4], []])] == [5, 4]
    assert reciprocal_rank_fusion([]) == []
