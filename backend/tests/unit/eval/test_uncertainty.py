"""Bootstrap intervals, the paired difference, exact McNemar and unit pairing.

The McNemar p-values below are worked out by hand: with n discordant pairs and m the smaller
side, the two-sided exact p is min(1, 2 * sum_{i<=m} C(n, i) / 2^n).
"""

import random

import pytest

from helpdesk_eval.common.uncertainty import (
    BootstrapSettings,
    bootstrap_interval,
    mcnemar_exact_p,
    mcnemar_table,
    pair_units,
    paired_difference_interval,
)


def mean(values) -> float:
    return sum(values) / len(values)


def test_the_interval_of_a_constant_is_the_constant() -> None:
    interval = bootstrap_interval([1, 1, 1, 1], mean)

    assert interval is not None
    assert (interval.estimate, interval.low, interval.high) == (1, 1, 1)


def test_no_units_give_no_interval() -> None:
    assert bootstrap_interval([], mean) is None


def test_two_units_zero_and_one_span_the_whole_range() -> None:
    """The mean of a resample of [0, 1] is 0 with probability 1/4, 0.5 with 1/2 and 1 with 1/4,
    so both 2.5% and 97.5% percentiles are the extremes."""
    interval = bootstrap_interval([0, 1], mean)

    assert interval is not None
    assert (interval.estimate, interval.low, interval.high) == (0.5, 0.0, 1.0)


def test_the_bounds_are_the_2_5th_and_97_5th_percentile_of_the_resampled_statistics() -> None:
    """The statistic returns the number of calls so far, so the 1000 resamples are 1..1000: 25
    of them lie below 26 and 25 above 975."""
    calls = []

    def counting(_units) -> float:
        calls.append(1)
        return float(len(calls))

    interval = bootstrap_interval([0, 1], counting, BootstrapSettings(seed=1, resamples=1000))

    assert interval is not None
    assert (interval.low, interval.high) == (26.0, 975.0)


def test_different_seeds_give_different_intervals_and_one_seed_always_the_same_one() -> None:
    units = list(range(40))

    def interval(seed: int):
        return bootstrap_interval(units, mean, BootstrapSettings(seed=seed, resamples=300))

    assert interval(1) == interval(1)
    assert interval(1) != interval(2)


def test_the_interval_narrows_as_units_increase() -> None:
    def width(count: int) -> float:
        interval = bootstrap_interval([index % 2 for index in range(count)], mean)
        assert interval is not None
        return interval.high - interval.low

    assert width(200) < width(20)


def test_the_same_seed_gives_the_same_interval_and_the_global_generator_is_untouched() -> None:
    units = [1, 0, 0, 1, 1, 0, 1, 1, 1, 0]
    settings = BootstrapSettings(seed=7, resamples=500)
    random.seed(123)
    expected_next = random.random()  # noqa: S311
    random.seed(123)

    first = bootstrap_interval(units, mean, settings)
    second = bootstrap_interval(units, mean, settings)

    assert first == second
    assert random.random() == expected_next  # noqa: S311


def test_the_interval_records_seed_resamples_level_and_units() -> None:
    interval = bootstrap_interval([1, 0, 1], mean, BootstrapSettings(seed=9, resamples=200))

    assert interval is not None
    assert (interval.seed, interval.resamples, interval.level, interval.units) == (9, 200, 0.95, 3)


def test_a_difference_that_is_always_one_has_an_interval_of_one() -> None:
    pairs = [(0, 1), (1, 2), (5, 6)]

    interval = paired_difference_interval(pairs, mean, mean)

    assert interval is not None
    assert (interval.estimate, interval.low, interval.high) == pytest.approx((1, 1, 1))


def test_a_difference_that_changes_sign_has_an_interval_containing_zero() -> None:
    pairs = [(0, 1), (1, 0), (0, 1), (1, 0), (0, 0), (1, 1)]

    interval = paired_difference_interval(pairs, mean, mean)

    assert interval is not None
    assert interval.estimate == 0
    assert interval.low < 0 < interval.high


@pytest.mark.parametrize(
    ("only_a", "only_b", "expected"),
    [
        (0, 0, 1.0),
        (5, 0, 2 / 32),
        (0, 6, 2 / 64),
        (3, 1, 10 / 16),
        (2, 2, 1.0),
        (8, 2, 112 / 1024),
    ],
)
def test_mcnemar_exact_p_matches_the_hand_computed_value(
    only_a: int, only_b: int, expected: float
) -> None:
    """n=5, m=0: 2*1/32. n=6, m=0: 2*1/64. n=4, m=1: 2*(1+4)/16. n=4, m=2: 2*11/16 capped at 1.
    n=10, m=2: 2*(1+10+45)/1024."""
    assert mcnemar_exact_p(only_a, only_b) == pytest.approx(expected)


def test_mcnemar_p_is_symmetric_in_the_two_sides() -> None:
    assert mcnemar_exact_p(7, 2) == mcnemar_exact_p(2, 7)


def test_the_table_counts_each_kind_of_pair() -> None:
    table = mcnemar_table(
        [(True, True), (True, False), (False, True), (False, True), (False, False)]
    )

    assert (table.both, table.only_a, table.only_b, table.neither) == (1, 1, 2, 1)
    assert table.discordant == 3


def test_pairing_keeps_common_units_and_names_the_dropped_ones() -> None:
    pairing = pair_units(
        {"x": 1, "y": 2, "z": 3},
        {"y": 20, "z": 30, "w": 40},
        excluded_a={"w": "not graded"},
        excluded_b={"x": "not graded"},
    )

    assert pairing.pairs == (("y", 2, 20), ("z", 3, 30))
    assert {(unit.id, unit.reason) for unit in pairing.dropped} == {
        ("x", "not graded in B"),
        ("w", "not graded in A"),
    }


def test_a_unit_missing_from_one_side_without_a_reason_is_reported_as_absent() -> None:
    pairing = pair_units({"x": 1}, {}, excluded_a={}, excluded_b={})

    assert [(unit.id, unit.reason) for unit in pairing.dropped] == [("x", "absent from B")]
