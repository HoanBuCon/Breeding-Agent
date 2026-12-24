"""Paired comparison of two intake runs (D2) on fabricated records.

Hand-computed case: four samples, graded fields branch and service. A gets service right on I1
and I4 (2/4) and branch right on I1, I2, I4 (3/4); B gets everything right. Service: difference
+0.5, McNemar only_b = 2 (I2, I3), p = 2 * (1/4) = 0.5. Branch: only_b = 1 (I3), p = 2 * (1/2)
capped at 1.
"""

from typing import Any

import pytest
from eval_records import intake_record

from helpdesk_eval.common.uncertainty import BootstrapSettings
from helpdesk_eval.compare.comparison import ComparisonRefused
from helpdesk_eval.compare.intake import compare_intake

SETTINGS = BootstrapSettings(seed=1, resamples=300)
RIGHT = {"branch": True, "service": True}


def side_a(**options: Any) -> list:
    return [
        intake_record("I1", RIGHT, **options),
        intake_record("I2", {"branch": True, "service": False}, **options),
        intake_record("I3", {"branch": False, "service": False}, **options),
        intake_record("I4", RIGHT, **options),
    ]


def side_b(**options: Any) -> list:
    return [intake_record(f"I{n}", RIGHT, run_id="intake-b", **options) for n in range(1, 5)]


def compare(records_a, records_b):
    return compare_intake(records_a, records_b, "run-a", "run-b", SETTINGS)


def named(items, name):
    return next(item for item in items if item.name == name)


def test_field_accuracy_and_difference_follow_the_hand_computed_values() -> None:
    comparison = compare(side_a(), side_b())

    service = named(comparison.differences, "service")
    assert (service.rate_a, service.rate_b) == (0.5, 1.0)
    assert service.difference.estimate == pytest.approx(0.5)
    assert named(comparison.differences, "branch").rate_a == 0.75
    assert [item.name for item in comparison.differences] == ["branch", "service", "all fields"]
    assert named(comparison.differences, "all fields").rate_a == 0.5
    table = named(comparison.mcnemar, "service").table
    assert (table.only_a, table.only_b) == (0, 2)
    assert named(comparison.mcnemar, "service").p_value == pytest.approx(0.5)


def test_ungraded_samples_and_changed_gold_are_not_paired() -> None:
    records_b = [
        *side_b()[:2],
        intake_record("I3", RIGHT, run_id="intake-b", gold_service="SV-99"),
        intake_record("I4", {}, run_id="intake-b", status="infra_error"),
    ]

    comparison = compare(side_a(), records_b)

    assert comparison.paired_units == 2
    assert [(unit.id, unit.reason) for unit in comparison.dropped] == [
        ("I3", "gold changed in B"),
        ("I4", "status infra_error in B"),
    ]


def test_runs_of_different_data_are_refused() -> None:
    for options, word in (({"dataset_sha256": "other"}, "dataset"), ({"split": "test"}, "split")):
        with pytest.raises(ComparisonRefused, match=word):
            compare(side_a(), side_b(**options))
