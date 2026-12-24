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


def test_a_difference_that_changes_sign_has_an_interval_containing_zero() -> None:
    pairs = [(0, 1), (1, 0), (0, 1), (1, 0), (0, 0), (1, 1)]

    interval = paired_difference_interval(pairs, mean, mean)

    assert interval is not None
    assert interval.estimate == 0
    assert interval.low < 0 < interval.high


def test_mcnemar_exact_p_matches_the_hand_computed_value() -> None:
    """n=5, m=0: 2*1/32. n=4, m=1: 2*(1+4)/16. n=4, m=2: 2*11/16 capped at 1.
    n=10, m=2: 2*(1+10+45)/1024."""
    for only_a, only_b, expected in (
        (0, 0, 1.0),
        (5, 0, 2 / 32),
        (3, 1, 10 / 16),
        (2, 2, 1.0),
        (8, 2, 112 / 1024),
    ):
        assert mcnemar_exact_p(only_a, only_b) == pytest.approx(expected)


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
