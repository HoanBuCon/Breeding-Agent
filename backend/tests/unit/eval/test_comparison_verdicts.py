"""The wording rule of EVALUATION_PLAN section 4: no "better" when the interval holds 0."""

import pytest

from helpdesk_eval.common.uncertainty import Interval, mcnemar_exact_p, mcnemar_table
from helpdesk_eval.compare.comparison import (
    McNemarResult,
    MetricDifference,
    difference_verdict,
    mcnemar_verdict,
    overall_verdict,
)


def difference(low: float, high: float, estimate: float, units: int = 20) -> MetricDifference:
    return MetricDifference("m", 0.5, 0.6, Interval(estimate, low, high, 0.95, 100, 1, units))


def mcnemar(only_a: int, only_b: int) -> McNemarResult:
    table = mcnemar_table([(True, False)] * only_a + [(False, True)] * only_b)
    return McNemarResult("m", table, mcnemar_exact_p(only_a, only_b))


def test_an_interval_holding_zero_is_inconclusive() -> None:
    assert difference_verdict(difference(-0.1, 0.3, 0.1), "A", "B").startswith(
        "không kết luận được"
    )


@pytest.mark.parametrize("edge", [(0.0, 0.3, 0.1), (-0.3, 0.0, -0.1)])
def test_an_interval_that_touches_zero_is_inconclusive(edge: tuple[float, float, float]) -> None:
    assert difference_verdict(difference(*edge), "A", "B").startswith("không kết luận được")


def test_an_interval_above_zero_names_b_and_one_below_names_a() -> None:
    assert difference_verdict(difference(0.05, 0.3, 0.2), "A", "B").startswith("B cao hơn")
    assert difference_verdict(difference(-0.3, -0.05, -0.2), "A", "B").startswith("A cao hơn")


def test_a_single_unit_never_concludes() -> None:
    verdict = difference_verdict(difference(0.2, 0.2, 0.2, units=1), "A", "B")

    assert verdict.startswith("không kết luận được")
    assert "1 đơn vị" in verdict


def test_mcnemar_without_discordant_pairs_is_inconclusive_and_says_why() -> None:
    assert "không có cặp bất đồng" in mcnemar_verdict(mcnemar(0, 0), "A", "B")


def test_mcnemar_p_at_or_above_the_level_is_inconclusive() -> None:
    """5 against 0 gives p = 2/32 = 0.0625; 4 against 0 gives 2/16 = 0.125."""
    assert mcnemar_verdict(mcnemar(5, 0), "A", "B").startswith("không kết luận được")
    assert mcnemar_verdict(mcnemar(0, 4), "A", "B").startswith("không kết luận được")


def test_mcnemar_p_below_the_level_names_the_side_with_more_wins() -> None:
    """6 against 0 gives p = 2/64 = 0.03125."""
    assert mcnemar_verdict(mcnemar(0, 6), "A", "B").startswith("B cao hơn")
    assert mcnemar_verdict(mcnemar(6, 0), "A", "B").startswith("A cao hơn")


def test_an_interval_above_zero_with_a_non_significant_mcnemar_is_inconclusive() -> None:
    """4 against 0 gives p = 2/16 = 0.125, which is not below 0.05."""
    verdict = overall_verdict(difference(0.02, 0.3, 0.2), mcnemar(0, 4), "A", "B")

    assert verdict.startswith("không kết luận được")
    assert "McNemar" in verdict
    assert "p = 0.1250 >= 0.05" in verdict
    assert "cao hơn" not in verdict


def test_an_interval_above_zero_with_a_mcnemar_without_discordant_pairs_is_inconclusive() -> None:
    verdict = overall_verdict(difference(0.02, 0.3, 0.2), mcnemar(0, 0), "A", "B")

    assert verdict.startswith("không kết luận được")
    assert "không có cặp bất đồng" in verdict


def test_both_tests_significant_in_the_same_direction_name_the_higher_side() -> None:
    assert overall_verdict(difference(0.05, 0.3, 0.2), mcnemar(0, 6), "A", "B").startswith(
        "B cao hơn"
    )
    assert overall_verdict(difference(-0.3, -0.05, -0.2), mcnemar(6, 0), "A", "B").startswith(
        "A cao hơn"
    )


def test_tests_that_point_to_opposite_sides_are_inconclusive() -> None:
    verdict = overall_verdict(difference(0.05, 0.3, 0.2), mcnemar(6, 0), "A", "B")

    assert verdict.startswith("không kết luận được")
    assert "ngược nhau" in verdict


def test_a_significant_mcnemar_does_not_rescue_an_interval_that_holds_zero() -> None:
    verdict = overall_verdict(difference(-0.1, 0.3, 0.1), mcnemar(0, 6), "A", "B")

    assert verdict.startswith("không kết luận được")
    assert "khoảng tin cậy" in verdict


def test_a_metric_without_a_mcnemar_keeps_the_interval_rule() -> None:
    assert overall_verdict(difference(0.05, 0.3, 0.2), None, "A", "B").startswith("B cao hơn")
    assert overall_verdict(difference(-0.1, 0.3, 0.1), None, "A", "B").startswith(
        "không kết luận được"
    )


def test_a_very_small_p_is_shown_as_below_one_in_ten_thousand() -> None:
    verdict = overall_verdict(difference(0.05, 0.3, 0.2), mcnemar(0, 20), "A", "B")

    assert "p < 0.0001" in verdict
