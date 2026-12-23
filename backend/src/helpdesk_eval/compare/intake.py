"""Paired comparison of two intake runs on the same samples, A against B (D2).

The unit is the sample. A field is compared over the samples whose gold has a value for it, which
is the same set on both sides because samples whose gold differs are not paired.
"""

from collections.abc import Sequence

from helpdesk_eval.common.uncertainty import (
    DEFAULT_SETTINGS,
    BootstrapSettings,
    mean_of,
    pair_units,
)
from helpdesk_eval.compare.comparison import (
    Comparison,
    ComparisonRefused,
    mcnemar_result,
    metric_difference,
    require_pairs,
    setting_notes,
)
from helpdesk_eval.intake.grading import FIELDS
from helpdesk_eval.intake.report import ALL_FIELDS
from helpdesk_eval.intake.results import IntakeRecord

COMPARED_SETTINGS = (
    "agent_config",
    "policy_mode",
    "prompt_version",
    "model",
    "simulator_model",
    "retrieval_mode",
    "doc_qa_mode",
    "commit",
)
GOLD_CHANGED = "gold changed"


def compare_intake(
    records_a: Sequence[IntakeRecord],
    records_b: Sequence[IntakeRecord],
    label_a: str,
    label_b: str,
    settings: BootstrapSettings = DEFAULT_SETTINGS,
) -> Comparison:
    notes = _require_same_dataset(records_a, records_b)
    graded_a, excluded_a = _graded_by_sample(records_a)
    graded_b, excluded_b = _graded_by_sample(records_b)
    for sample_id in graded_a.keys() & graded_b.keys():
        if graded_a[sample_id].gold != graded_b[sample_id].gold:
            del graded_b[sample_id]
            excluded_b[sample_id] = GOLD_CHANGED
    pairing = pair_units(graded_a, graded_b, excluded_a=excluded_a, excluded_b=excluded_b)
    require_pairs(pairing, "sample")
    pairs = [(a, b) for _, a, b in pairing.pairs]
    outcomes = _field_outcomes(pairs)
    differences = [
        metric_difference(name, field_outcomes, mean_of, mean_of, settings, test=name)
        for name, field_outcomes in outcomes
    ]
    tests = [mcnemar_result(name, field_outcomes) for name, field_outcomes in outcomes]
    return Comparison(
        title="Intake comparison (D2)",
        unit_name="samples",
        label_a=label_a,
        label_b=label_b,
        paired_units=len(pairs),
        settings=settings,
        dropped=pairing.dropped,
        differences=tuple(item for item in differences if item is not None),
        mcnemar=tuple(item for item in tests if item is not None),
        notes=(
            *notes,
            *setting_notes(
                COMPARED_SETTINGS, [r.metadata for r in records_a], [r.metadata for r in records_b]
            ),
        ),
    )


def _require_same_dataset(
    records_a: Sequence[IntakeRecord], records_b: Sequence[IntakeRecord]
) -> list[str]:
    splits = ({run.split for run in records_a}, {run.split for run in records_b})
    if splits[0] != splits[1]:
        raise ComparisonRefused(
            f"the runs are from different splits (A {sorted(splits[0])}, B {sorted(splits[1])})"
        )
    hashes_a = {run.dataset_sha256 for run in records_a}
    hashes_b = {run.dataset_sha256 for run in records_b}
    if None in hashes_a | hashes_b:
        return ["dataset hash is missing in an older record, so the same dataset file is assumed"]
    if hashes_a != hashes_b:
        raise ComparisonRefused("the runs used different dataset files (dataset hash differs)")
    return []


def _graded_by_sample(
    records: Sequence[IntakeRecord],
) -> tuple[dict[str, IntakeRecord], dict[str, str]]:
    graded = {record.sample_id: record for record in records if record.graded}
    excluded = {
        record.sample_id: f"status {record.status}" for record in records if not record.graded
    }
    return graded, excluded


def _field_outcomes(
    pairs: Sequence[tuple[IntakeRecord, IntakeRecord]],
) -> list[tuple[str, list[tuple[bool, bool]]]]:
    """Per field the (correct in A, correct in B) outcomes of the samples it applies to, then
    every field at once; a field no sample applies to is absent."""
    by_field = [
        (
            name,
            [
                (a.field_correct[name] is True, b.field_correct[name] is True)
                for a, b in pairs
                if a.field_correct.get(name) is not None and b.field_correct.get(name) is not None
            ],
        )
        for name in FIELDS
    ]
    everything = (ALL_FIELDS, [(a.all_correct, b.all_correct) for a, b in pairs])
    return [item for item in [*by_field, everything] if item[1]]
