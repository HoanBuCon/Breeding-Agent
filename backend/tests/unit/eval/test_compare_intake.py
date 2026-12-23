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
from helpdesk_eval.compare.comparison import ComparisonRefused, markdown_comparison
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
    assert named(comparison.differences, "all fields").rate_a == 0.5


def test_mcnemar_is_computed_per_field() -> None:
    comparison = compare(side_a(), side_b())

    service = named(comparison.mcnemar, "service")
    assert (service.table.only_a, service.table.only_b) == (0, 2)
    assert service.p_value == pytest.approx(0.5)
    assert named(comparison.mcnemar, "branch").p_value == 1.0


def test_a_field_the_gold_does_not_apply_to_is_left_out() -> None:
    names = [item.name for item in compare(side_a(), side_b()).differences]

    assert "ticket_type" not in names
    assert names == ["branch", "service", "all fields"]


def test_a_sample_not_graded_on_one_side_is_dropped_and_named() -> None:
    records_b = [*side_b()[:3], intake_record("I4", {}, run_id="intake-b", status="infra_error")]

    comparison = compare(side_a(), records_b)

    assert comparison.paired_units == 3
    assert [(unit.id, unit.reason) for unit in comparison.dropped] == [
        ("I4", "status infra_error in B")
    ]


def test_a_sample_whose_gold_changed_is_not_paired() -> None:
    records_b = [*side_b()[:3], intake_record("I4", RIGHT, run_id="intake-b", gold_service="SV-99")]

    comparison = compare(side_a(), records_b)

    assert comparison.paired_units == 3
    assert [(unit.id, unit.reason) for unit in comparison.dropped] == [("I4", "gold changed in B")]


def test_different_dataset_hashes_are_refused() -> None:
    with pytest.raises(ComparisonRefused, match="dataset"):
        compare(side_a(), side_b(dataset_sha256="other"))


def test_different_splits_are_refused() -> None:
    with pytest.raises(ComparisonRefused, match="split"):
        compare(side_a(), side_b(split="test"))


def test_a_missing_dataset_hash_is_noted_not_refused() -> None:
    comparison = compare(side_a(dataset_sha256=None), side_b())

    assert any("hash" in note for note in comparison.notes)


def test_no_sample_in_common_is_refused() -> None:
    other = [intake_record("Z1", RIGHT, run_id="intake-b")]

    with pytest.raises(ComparisonRefused, match="nothing to pair"):
        compare(side_a(), other)


def test_the_text_states_the_verdict_for_an_inconclusive_difference() -> None:
    text = markdown_comparison(compare(side_a(), side_b()))

    assert "không kết luận được" in text
    assert "300 resamples, seed 1" in text


def test_an_interval_excluding_zero_does_not_beat_a_non_significant_mcnemar() -> None:
    """20 samples, 4 of them right only in B: the bootstrap interval of +0.2 excludes 0
    (P(no improved sample in a resample) = 0.8^20 = 0.0115 < 0.025) but McNemar gives
    p = 2 * (1/16) = 0.125."""
    records_a = [
        intake_record(f"I{n}", {"service": True}, run_id="intake-a") for n in range(16)
    ] + [intake_record(f"I{n}", {"service": False}, run_id="intake-a") for n in range(16, 20)]
    records_b = [intake_record(f"I{n}", {"service": True}, run_id="intake-b") for n in range(20)]

    comparison = compare_intake(records_a, records_b, "run-a", "run-b", BootstrapSettings(1, 2000))

    service = named(comparison.differences, "service")
    assert service.difference.low > 0
    assert named(comparison.mcnemar, "service").p_value == pytest.approx(0.125)
    row = next(
        line
        for line in markdown_comparison(comparison).splitlines()
        if line.startswith("| service")
    )
    assert "không kết luận được" in row
    assert "cao hơn" not in row
