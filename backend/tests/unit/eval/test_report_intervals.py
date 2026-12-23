"""The scenario report shows a bootstrap interval next to each rate."""

import pytest
from eval_records import scenario_runs

from helpdesk_eval.common.uncertainty import BootstrapSettings
from helpdesk_eval.scenarios.report import markdown_report, summarize

SETTINGS = BootstrapSettings(seed=3, resamples=400)


def test_a_rate_that_is_the_same_in_every_scenario_has_a_degenerate_interval() -> None:
    records = [r for n in range(4) for r in scenario_runs(f"S{n}", "pp")]

    (summary,) = summarize(records, SETTINGS)

    assert summary.pass_at_1_interval is not None
    assert (summary.pass_at_1_interval.low, summary.pass_at_1_interval.high) == (1.0, 1.0)


def test_pass_hat_k_resamples_only_the_scenarios_with_k_graded_runs() -> None:
    records = [*scenario_runs("S1", "pp"), *scenario_runs("S2", "pf"), *scenario_runs("S3", "pi")]

    (summary,) = summarize(records, SETTINGS)

    assert summary.pass_hat_k_interval is not None
    assert summary.pass_hat_k_interval.units == 2
    assert summary.pass_hat_k_interval.estimate == 0.5
    assert summary.pass_at_1_interval is not None
    assert summary.pass_at_1_interval.units == 3
    assert summary.pass_at_1_interval.estimate == pytest.approx(4 / 5)


def test_the_k_runs_of_a_scenario_are_resampled_together() -> None:
    """Two scenarios, one passing both runs and one failing both: a resample holds 0, 1 or 2
    copies of the passing one, so the pass@1 interval spans [0, 1]. Resampling single runs
    would give a narrower interval."""
    records = [*scenario_runs("S1", "pp"), *scenario_runs("S2", "ff")]

    (summary,) = summarize(records, SETTINGS)

    assert summary.pass_at_1_interval is not None
    assert (summary.pass_at_1_interval.low, summary.pass_at_1_interval.high) == (0.0, 1.0)


def test_the_markdown_states_the_method_seed_and_interval() -> None:
    records = [r for n in range(5) for r in scenario_runs(f"S{n}", "pf")]

    text = markdown_report(records, SETTINGS)

    assert "50.0% [" in text
    assert "400 resamples, seed 3" in text


def test_a_configuration_without_graded_runs_has_no_interval() -> None:
    (summary,) = summarize(scenario_runs("S1", "ii"), SETTINGS)

    assert summary.pass_at_1_interval is None
    assert summary.pass_hat_k_interval is None
