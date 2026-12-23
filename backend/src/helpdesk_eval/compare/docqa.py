"""Paired comparison of two D3 end-to-end variants on the same questions, A against B (E5).

The unit is the question with its k runs. "Correct" is ``DocqaRecord.correct``: the judge on an
answerable question, the refusal check on the others. Answer correctness is compared only when
answerable questions were judged on both sides.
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
    MetricDifference,
    differing_values,
    mcnemar_result,
    metric_difference,
    require_pairs,
    setting_notes,
)
from helpdesk_eval.docqa.records import DocqaRecord, records_by_question
from helpdesk_eval.docqa.report import planned_repeats

COMPARED_SETTINGS = (
    "agent_config",
    "policy_mode",
    "prompt_version",
    "model",
    "retrieval_mode",
    "doc_qa_mode",
    "embedder",
    "reranker",
    "commit",
)
CORRECT_IN_ALL_K = "correct in all k"
UNGRADED = "no graded run"
NOT_JUDGED_NOTE = (
    "answer correctness is not compared: no answerable question is judged on both sides"
)

Runs = list[DocqaRecord]
Pairs = list[tuple[Runs, Runs]]


def compare_docqa(
    records_a: Sequence[DocqaRecord],
    records_b: Sequence[DocqaRecord],
    label_a: str,
    label_b: str,
    settings: BootstrapSettings = DEFAULT_SETTINGS,
) -> Comparison:
    """``records_*`` are the runs of one variant each."""
    _require_same_dataset(records_a, records_b)
    graded_a, excluded_a = _graded(records_a)
    graded_b, excluded_b = _graded(records_b)
    pairing = pair_units(graded_a, graded_b, excluded_a=excluded_a, excluded_b=excluded_b)
    require_pairs(pairing, "question")
    pairs = [(a, b) for _, a, b in pairing.pairs]
    decided = [(a, b) for a, b in pairs if _decided(a) and _decided(b)]
    notes = []
    undecided = [name for name, a, b in pairing.pairs if not (_decided(a) and _decided(b))]
    if undecided:
        notes.append(f"correctness leaves out questions not judged: {', '.join(undecided)}")
    if not any(a[0].label == "answerable" for a, _ in decided):
        notes.append(NOT_JUDGED_NOTE)
        decided = []
    full_k, k_note = _full_k(decided, planned_repeats(records_a), planned_repeats(records_b))
    mcnemar = mcnemar_result(CORRECT_IN_ALL_K, [(_all(a), _all(b)) for a, b in full_k])
    differences = [
        _difference(CORRECT_IN_ALL_K, full_k, _share_all, settings, CORRECT_IN_ALL_K),
        _difference("correct@1", decided, _correct_rate, settings),
        _difference("correct refusal", _refusals(pairs), _refusal_rate, settings),
        _difference("citation precision", _cited(pairs), _precision, settings),
    ]
    notes += k_note + _setting_notes(records_a, records_b)
    return Comparison(
        title="Document Q&A comparison (D3 end to end)",
        unit_name="questions",
        label_a=label_a,
        label_b=label_b,
        paired_units=len(pairs),
        settings=settings,
        dropped=pairing.dropped,
        differences=tuple(item for item in differences if item is not None),
        mcnemar=(mcnemar,) if mcnemar is not None else (),
        notes=tuple(notes),
    )


def _difference(
    name, pairs: Pairs, metric, settings, test: str | None = None
) -> MetricDifference | None:
    return metric_difference(name, pairs, metric, metric, settings, test=test)


def _require_same_dataset(
    records_a: Sequence[DocqaRecord], records_b: Sequence[DocqaRecord]
) -> None:
    for name in ("split", "dataset_sha256"):
        values_a = {getattr(r, name) for r in records_a}
        values_b = {getattr(r, name) for r in records_b}
        if values_a != values_b:
            raise ComparisonRefused(f"the runs differ in {name}, so the questions are not the same")


def _graded(records: Sequence[DocqaRecord]) -> tuple[dict[str, Runs], dict[str, str]]:
    graded = records_by_question([r for r in records if r.graded])
    excluded = {r.question_id: UNGRADED for r in records if r.question_id not in graded}
    return graded, excluded


def _decided(runs: Runs) -> bool:
    return all(run.correct is not None for run in runs)


def _all(runs: Runs) -> bool:
    return all(run.correct for run in runs)


def _full_k(pairs: Pairs, k_a: int, k_b: int) -> tuple[Pairs, list[str]]:
    if k_a != k_b:
        return [], [f"correct in all k is not compared: k differs (A {k_a}, B {k_b})"]
    full = [(a, b) for a, b in pairs if len(a) == k_a and len(b) == k_b]
    short = sorted({a[0].question_id for a, b in pairs if len(a) != k_a or len(b) != k_b})
    note = f"correct in all k leaves out questions without k graded runs: {', '.join(short)}"
    return full, [note] if short else []


def _refusals(pairs: Pairs) -> Pairs:
    return [(a, b) for a, b in pairs if a[0].label != "answerable"]


def _cited(pairs: Pairs) -> Pairs:
    def cites(runs: Runs) -> bool:
        return any(run.grade and run.grade.cited for run in runs)

    return [(a, b) for a, b in pairs if a[0].label == "answerable" and cites(a) and cites(b)]


def _share_all(units: Sequence[Runs]) -> float:
    return mean_of([_all(runs) for runs in units])


def _correct_rate(units: Sequence[Runs]) -> float:
    return mean_of([bool(run.correct) for runs in units for run in runs])


def _refusal_rate(units: Sequence[Runs]) -> float:
    return mean_of(
        [bool(run.grade and run.grade.correct_refusal) for runs in units for run in runs]
    )


def _precision(units: Sequence[Runs]) -> float:
    grades = [run.grade for runs in units for run in runs if run.grade]
    return sum(g.cited_gold for g in grades) / sum(len(g.cited) for g in grades)


def _setting_notes(records_a: Sequence[DocqaRecord], records_b: Sequence[DocqaRecord]) -> list[str]:
    notes = setting_notes(
        COMPARED_SETTINGS, [r.metadata for r in records_a], [r.metadata for r in records_b]
    )
    judges = differing_values(
        "judge",
        {f"{r.judgement.model} {r.judgement.prompt_version}" for r in records_a if r.judgement},
        {f"{r.judgement.model} {r.judgement.prompt_version}" for r in records_b if r.judgement},
    )
    notes += [judges] if judges else []
    for label, records in (("A", records_a), ("B", records_b)):
        other = sum(bool(set(r.modes_ran) - {r.mode}) for r in records)
        if other:
            notes.append(f"{other} run(s) of {label} show another doc_qa mode in their trace")
    return notes
