"""Paired comparison of two scenario runs (D1) on fabricated records.

Hand-computed case used by several tests, k = 2: A passes S1 and S2 both times, S3 once and S4
never; B passes everything. pass@1: A 5/8 = 0.625, B 1.0. pass^k: A 2/4, B 4/4. McNemar on
"passed every run": only B passed S3 and S4, so n = 2, m = 0, p = 2 * (1/4) = 0.5.
"""

from typing import Any

import pytest
from eval_records import scenario_runs

from helpdesk_eval.common.uncertainty import BootstrapSettings
from helpdesk_eval.compare.comparison import ComparisonRefused, markdown_comparison
from helpdesk_eval.compare.scenarios import compare_scenarios

SETTINGS = BootstrapSettings(seed=1, resamples=300)


def side_a() -> list:
    return [
        *scenario_runs("S1", "pp"),
        *scenario_runs("S2", "pp"),
        *scenario_runs("S3", "pf"),
        *scenario_runs("S4", "ff"),
    ]


def side_b(**options: Any) -> list:
    return [
        run
        for scenario in ("S1", "S2", "S3", "S4")
        for run in scenario_runs(scenario, "pp", run_id="run-b", **options)
    ]


def compare(records_a, records_b):
    return compare_scenarios(records_a, records_b, "A1 of run-a", "A1 of run-b", SETTINGS)


def named(comparison, name):
    return next(item for item in comparison.differences if item.name == name)


def test_pass_rates_and_the_difference_follow_the_hand_computed_values() -> None:
    comparison = compare(side_a(), side_b())

    pass_at_1 = named(comparison, "pass@1")
    assert (pass_at_1.rate_a, pass_at_1.rate_b) == (0.625, 1.0)
    assert pass_at_1.difference.estimate == pytest.approx(0.375)
    pass_hat_k = named(comparison, "pass^k")
    assert (pass_hat_k.rate_a, pass_hat_k.rate_b) == (0.5, 1.0)
    assert comparison.paired_units == 4


def test_mcnemar_uses_scenarios_that_passed_every_run() -> None:
    (result,) = compare(side_a(), side_b()).mcnemar

    assert (result.table.both, result.table.only_a, result.table.only_b) == (2, 0, 2)
    assert result.p_value == pytest.approx(0.5)


def test_a_scenario_without_a_graded_run_is_dropped_and_named() -> None:
    records_a = [*side_a(), *scenario_runs("S5", "ii")]
    records_b = [*side_b(), *scenario_runs("S5", "pp", run_id="run-b")]

    comparison = compare(records_a, records_b)

    assert comparison.paired_units == 4
    assert [(unit.id, unit.reason) for unit in comparison.dropped] == [("S5", "no graded run in A")]


def test_a_scenario_with_fewer_than_k_graded_runs_only_leaves_the_pass_hat_k_comparison() -> None:
    records_a = [*side_a(), *scenario_runs("S5", "pi")]
    records_b = [*side_b(), *scenario_runs("S5", "pp", run_id="run-b")]

    comparison = compare(records_a, records_b)

    assert comparison.paired_units == 5
    assert (comparison.mcnemar[0].table.pairs) == 4
    assert any("S5" in note and "pass^k" in note for note in comparison.notes)


def test_a_changed_scenario_file_is_not_paired() -> None:
    records_b = [
        *side_b()[:6],
        *scenario_runs("S4", "pp", run_id="run-b", sha="other"),
    ]

    comparison = compare(side_a(), records_b)

    assert comparison.paired_units == 3
    assert [(unit.id, unit.reason) for unit in comparison.dropped] == [
        ("S4", "scenario file changed in B")
    ]


def test_different_splits_are_refused() -> None:
    with pytest.raises(ComparisonRefused, match="split"):
        compare(side_a(), side_b(split="test"))


def test_no_scenario_in_common_is_refused() -> None:
    other = scenario_runs("Z9", "pp", run_id="run-b")

    with pytest.raises(ComparisonRefused, match="nothing to pair"):
        compare(side_a(), other)


def test_different_k_skips_pass_hat_k_and_says_so() -> None:
    records_b = [run for run in side_b() if run.repeat_index == 0]

    comparison = compare(side_a(), records_b)

    assert "pass^k" not in [item.name for item in comparison.differences]
    assert comparison.mcnemar == ()
    assert any("k differs" in note for note in comparison.notes)


def test_a_difference_of_settings_between_the_runs_is_noted() -> None:
    comparison = compare(side_a(), side_b(prompt_version="v2"))

    assert any("prompt_version differs" in note for note in comparison.notes)


def test_every_scenario_better_in_b_is_a_conclusive_verdict() -> None:
    records_a = [run for n in range(12) for run in scenario_runs(f"S{n}", "ff")]
    records_b = [run for n in range(12) for run in scenario_runs(f"S{n}", "pp", run_id="run-b")]

    text = markdown_comparison(compare(records_a, records_b))

    assert "A1 of run-b cao hơn" in text
    assert "không kết luận được" not in text


def test_a_balanced_exchange_of_failures_is_inconclusive() -> None:
    records_a = [
        *[r for n in range(3) for r in scenario_runs(f"S{n}", "pp")],
        *[r for n in range(3, 6) for r in scenario_runs(f"S{n}", "ff")],
    ]
    records_b = [
        *[r for n in range(3) for r in scenario_runs(f"S{n}", "ff", run_id="run-b")],
        *[r for n in range(3, 6) for r in scenario_runs(f"S{n}", "pp", run_id="run-b")],
    ]

    text = markdown_comparison(compare(records_a, records_b))

    assert "cao hơn" not in text
    assert text.count("không kết luận được") >= 3


def test_the_seed_and_resamples_are_stated_in_the_text() -> None:
    text = markdown_comparison(compare(side_a(), side_b()))

    assert "300 resamples, seed 1" in text
