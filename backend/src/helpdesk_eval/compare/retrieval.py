"""Paired comparison of two D3 retrieval reports on the same questions, A against B (E3).

The unit is the answerable question. Reports are read from the JSON files that
``docqa-retrieval`` writes; a skipped report has no outcomes and cannot be compared.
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
    differing_values,
    mcnemar_result,
    metric_difference,
    require_pairs,
)
from helpdesk_eval.docqa.retrieval import (
    QuestionOutcome,
    RetrievalReport,
    question_recall,
    question_reciprocal_rank,
)

FULL_RECALL = "every gold passage in the top 5"


def compare_retrieval(
    report_a: RetrievalReport,
    report_b: RetrievalReport,
    settings: BootstrapSettings = DEFAULT_SETTINGS,
) -> Comparison:
    notes = _require_comparable(report_a, report_b)
    pairing = pair_units(_answerable(report_a), _answerable(report_b), excluded_a={}, excluded_b={})
    require_pairs(pairing, "question")
    pairs = [(a, b) for _, a, b in pairing.pairs]
    recall = metric_difference(
        "Recall@5", pairs, _mean_recall, _mean_recall, settings, test=FULL_RECALL
    )
    reciprocal_rank = metric_difference(
        "MRR@10", pairs, _mean_reciprocal_rank, _mean_reciprocal_rank, settings
    )
    full_recall = mcnemar_result(
        FULL_RECALL,
        [(_found_all(a), _found_all(b)) for a, b in pairs],
    )
    return Comparison(
        title=f"Retrieval comparison (D3, {report_a.split})",
        unit_name="questions",
        label_a=report_a.mode,
        label_b=report_b.mode,
        paired_units=len(pairs),
        settings=settings,
        dropped=pairing.dropped,
        differences=tuple(item for item in (recall, reciprocal_rank) if item is not None),
        mcnemar=(full_recall,) if full_recall is not None else (),
        notes=(*notes, *_setting_notes(report_a, report_b)),
    )


def _require_comparable(report_a: RetrievalReport, report_b: RetrievalReport) -> list[str]:
    for label, report in (("A", report_a), ("B", report_b)):
        if report.status != "completed":
            raise ComparisonRefused(
                f"report {label} (mode {report.mode}) was skipped: {report.skipped_reason}"
            )
    if report_a.split != report_b.split:
        raise ComparisonRefused(
            f"the reports are from different splits (A {report_a.split}, B {report_b.split})"
        )
    if report_a.dataset_sha256 is None or report_b.dataset_sha256 is None:
        return ["dataset hash is missing in an older report, so the same dataset file is assumed"]
    if report_a.dataset_sha256 != report_b.dataset_sha256:
        raise ComparisonRefused("the reports used different dataset files (dataset hash differs)")
    return []


def _answerable(report: RetrievalReport) -> dict[str, QuestionOutcome]:
    return {o.id: o for o in report.outcomes if o.label == "answerable"}


def _mean_recall(outcomes: Sequence[QuestionOutcome]) -> float:
    return mean_of([question_recall(o) for o in outcomes])


def _mean_reciprocal_rank(outcomes: Sequence[QuestionOutcome]) -> float:
    return mean_of([question_reciprocal_rank(o) for o in outcomes])


def _found_all(outcome: QuestionOutcome) -> bool:
    return outcome.gold_found_in_top_5 == outcome.gold_total


def _setting_notes(report_a: RetrievalReport, report_b: RetrievalReport) -> list[str]:
    notes = [
        differing_values(name, [getattr(report_a, name)], [getattr(report_b, name)])
        for name in ("embedder", "reranker")
    ]
    return [note for note in notes if note is not None]
