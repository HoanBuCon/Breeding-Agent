"""Paired comparison of two scenario runs, A against B (D1, EVALUATION_PLAN sections 4 and 5).

The unit is the scenario: its graded runs under one configuration. Only scenarios usable on both
sides are paired; the others are listed with the reason, never dropped silently.
"""

from collections.abc import Sequence

from helpdesk_eval.common.records import GRADED_STATUSES
from helpdesk_eval.common.uncertainty import DEFAULT_SETTINGS, BootstrapSettings, pair_units
from helpdesk_eval.compare.comparison import (
    Comparison,
    ComparisonRefused,
    mcnemar_result,
    metric_difference,
    require_pairs,
    setting_notes,
)
from helpdesk_eval.scenarios.report import (
    ScenarioTally,
    completed_without_violation_rate,
    pass_at_1,
    pass_hat_k,
    planned_repeats,
    scenario_tallies,
)
from helpdesk_eval.scenarios.results import RunRecord

COMPARED_SETTINGS = (
    "agent_config",
    "policy_mode",
    "prompt_version",
    "model",
    "simulator_model",
    "retrieval_mode",
    "doc_qa_mode",
    "embedder",
    "reranker",
    "commit",
)
PASSED_EVERY_RUN = "passed every run"
UNGRADED = "no graded run"
FILE_CHANGED = "scenario file changed"


def compare_scenarios(
    records_a: Sequence[RunRecord],
    records_b: Sequence[RunRecord],
    label_a: str,
    label_b: str,
    settings: BootstrapSettings = DEFAULT_SETTINGS,
) -> Comparison:
    """``records_*`` are the runs of one configuration each (one run folder or a part of it)."""
    _require_same_split(records_a, records_b)
    tallies_a, excluded_a = _usable_tallies(records_a)
    tallies_b, excluded_b = _usable_tallies(records_b)
    for scenario_id in _changed_scenarios(records_a, records_b) & tallies_b.keys():
        del tallies_b[scenario_id]
        excluded_b[scenario_id] = FILE_CHANGED
    pairing = pair_units(tallies_a, tallies_b, excluded_a=excluded_a, excluded_b=excluded_b)
    require_pairs(pairing, "scenario")
    pairs = [(a, b) for _, a, b in pairing.pairs]
    differences = [
        metric_difference("pass@1", pairs, pass_at_1, pass_at_1, settings),
        metric_difference(
            "completed without violation",
            pairs,
            completed_without_violation_rate,
            completed_without_violation_rate,
            settings,
        ),
    ]
    full_k, notes = _full_k_pairs(
        pairing.pairs, planned_repeats(records_a), planned_repeats(records_b)
    )
    differences.append(
        metric_difference("pass^k", full_k, pass_hat_k, pass_hat_k, settings, test=PASSED_EVERY_RUN)
    )
    mcnemar = mcnemar_result(PASSED_EVERY_RUN, [(a.all_passed, b.all_passed) for a, b in full_k])
    notes += setting_notes(
        COMPARED_SETTINGS, [r.metadata for r in records_a], [r.metadata for r in records_b]
    )
    return Comparison(
        title="Scenario comparison (D1)",
        unit_name="scenarios",
        label_a=label_a,
        label_b=label_b,
        paired_units=len(pairs),
        settings=settings,
        dropped=pairing.dropped,
        differences=tuple(item for item in differences if item is not None),
        mcnemar=(mcnemar,) if mcnemar is not None else (),
        notes=tuple(notes),
    )


def _require_same_split(records_a: Sequence[RunRecord], records_b: Sequence[RunRecord]) -> None:
    splits_a = {run.split for run in records_a}
    splits_b = {run.split for run in records_b}
    if splits_a != splits_b:
        raise ComparisonRefused(
            f"the runs are from different splits (A {sorted(splits_a)}, B {sorted(splits_b)}), "
            "so the scenarios are not the same"
        )


def _usable_tallies(
    records: Sequence[RunRecord],
) -> tuple[dict[str, ScenarioTally], dict[str, str]]:
    tallies = scenario_tallies(run for run in records if run.status in GRADED_STATUSES)
    excluded = {run.scenario_id: UNGRADED for run in records if run.scenario_id not in tallies}
    return tallies, excluded


def _changed_scenarios(records_a: Sequence[RunRecord], records_b: Sequence[RunRecord]) -> set[str]:
    hashes_a = {run.scenario_id: run.scenario_sha256 for run in records_a}
    hashes_b = {run.scenario_id: run.scenario_sha256 for run in records_b}
    return {name for name in hashes_a.keys() & hashes_b.keys() if hashes_a[name] != hashes_b[name]}


def _full_k_pairs(
    pairs: Sequence[tuple[str, ScenarioTally, ScenarioTally]], k_a: int, k_b: int
) -> tuple[list[tuple[ScenarioTally, ScenarioTally]], list[str]]:
    """pass^k needs k graded runs on both sides and the same k; the scenarios without are named."""
    if k_a != k_b:
        return [], [f"pass^k is not compared: k differs (A {k_a}, B {k_b})"]
    full = [(a, b) for _, a, b in pairs if a.graded == k_a and b.graded == k_b]
    short = [name for name, a, b in pairs if a.graded != k_a or b.graded != k_b]
    notes = (
        [f"pass^k leaves out scenarios without k graded runs on both sides: {', '.join(short)}"]
        if short
        else []
    )
    return full, notes
