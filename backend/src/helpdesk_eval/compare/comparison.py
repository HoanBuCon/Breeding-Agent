"""What every paired comparison of two runs reports, and how it is worded.

Verdict rule (EVALUATION_PLAN section 4): never say one run is better when the interval of the
difference contains 0, or when the exact McNemar p-value is not below the significance level.
A metric that has a McNemar test gets one verdict that needs both to agree; the two tests are not
reported as separate verdicts, so a reader cannot quote one that the other contradicts.
"""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

from helpdesk_eval.common.records import RunMetadata
from helpdesk_eval.common.uncertainty import (
    SIGNIFICANCE_LEVEL,
    BootstrapSettings,
    DroppedUnit,
    Interval,
    McNemarTable,
    Pairing,
    mcnemar_exact_p,
    mcnemar_table,
    paired_difference_interval,
)

# One paired unit is enough to compute a difference but never enough to conclude anything.
MIN_UNITS_FOR_VERDICT = 2
INCONCLUSIVE = "không kết luận được"
MIN_P_SHOWN = 0.0001


class ComparisonRefused(Exception):
    """The two runs cannot be paired in a meaningful way; the message says why."""


@dataclass(frozen=True, slots=True)
class MetricDifference:
    name: str
    rate_a: float
    rate_b: float
    # Interval of rate_b - rate_a over the paired units
    difference: Interval
    # Name of the McNemar result on the same units whose p-value must agree with the interval
    test: str | None = None


@dataclass(frozen=True, slots=True)
class McNemarResult:
    name: str
    table: McNemarTable
    p_value: float


@dataclass(frozen=True, slots=True)
class Comparison:
    title: str
    unit_name: str
    label_a: str
    label_b: str
    paired_units: int
    settings: BootstrapSettings
    dropped: tuple[DroppedUnit, ...] = ()
    differences: tuple[MetricDifference, ...] = ()
    mcnemar: tuple[McNemarResult, ...] = ()
    notes: tuple[str, ...] = field(default=())


def require_pairs(pairing: Pairing, unit_name: str) -> None:
    if not pairing.pairs:
        dropped = ", ".join(f"{unit.id} ({unit.reason})" for unit in pairing.dropped[:5])
        raise ComparisonRefused(
            f"no {unit_name} is usable in both runs, so there is nothing to pair"
            + (f"; dropped: {dropped}" if dropped else "")
        )


def metric_difference[A, B](
    name: str,
    pairs: Sequence[tuple[A, B]],
    metric_a: Callable[[Sequence[A]], float],
    metric_b: Callable[[Sequence[B]], float],
    settings: BootstrapSettings,
    *,
    test: str | None = None,
) -> MetricDifference | None:
    interval = paired_difference_interval(pairs, metric_a, metric_b, settings)
    if interval is None:
        return None
    return MetricDifference(
        name,
        metric_a([a for a, _ in pairs]),
        metric_b([b for _, b in pairs]),
        interval,
        test,
    )


def mcnemar_result(name: str, outcomes: Sequence[tuple[bool, bool]]) -> McNemarResult | None:
    if not outcomes:
        return None
    table = mcnemar_table(outcomes)
    return McNemarResult(name, table, mcnemar_exact_p(table.only_a, table.only_b))


def differing_values(
    label: str, values_a: Iterable[object], values_b: Iterable[object]
) -> str | None:
    """A note naming a setting that is not the same in both runs, so a difference in results is
    not credited to the wrong cause; None when the values agree."""
    set_a = {str(value) for value in values_a}
    set_b = {str(value) for value in values_b}
    if set_a == set_b:
        return None
    return f"{label} differs: A {', '.join(sorted(set_a))} / B {', '.join(sorted(set_b))}"


def setting_notes(
    names: Sequence[str], metadata_a: Sequence[RunMetadata], metadata_b: Sequence[RunMetadata]
) -> list[str]:
    notes = [
        differing_values(
            name,
            (getattr(item, name) for item in metadata_a),
            (getattr(item, name) for item in metadata_b),
        )
        for name in names
    ]
    return [note for note in notes if note is not None]


def difference_verdict(item: MetricDifference, label_a: str, label_b: str) -> str:
    interval = item.difference
    if interval.units < MIN_UNITS_FOR_VERDICT:
        return f"{INCONCLUSIVE} (chỉ có {interval.units} đơn vị ghép cặp)"
    if interval.contains_zero:
        return f"{INCONCLUSIVE} (khoảng tin cậy của chênh lệch chứa 0)"
    higher = label_b if interval.estimate > 0 else label_a
    return f"{higher} cao hơn (khoảng tin cậy của chênh lệch không chứa 0)"


def mcnemar_verdict(item: McNemarResult, label_a: str, label_b: str) -> str:
    if item.table.discordant == 0:
        return f"{INCONCLUSIVE} (không có cặp bất đồng)"
    if item.p_value >= SIGNIFICANCE_LEVEL:
        return f"{INCONCLUSIVE} (p >= {SIGNIFICANCE_LEVEL})"
    higher = label_b if item.table.only_b > item.table.only_a else label_a
    return f"{higher} cao hơn (p < {SIGNIFICANCE_LEVEL})"


def overall_verdict(
    item: MetricDifference, test: McNemarResult | None, label_a: str, label_b: str
) -> str:
    """One sentence for a metric: a side is higher only if the interval excludes 0 and, when
    the metric has a McNemar test, that test is significant in the same direction."""
    by_interval = difference_verdict(item, label_a, label_b)
    if test is None or by_interval.startswith(INCONCLUSIVE):
        return by_interval
    by_test = mcnemar_verdict(test, label_a, label_b)
    if by_test.startswith(INCONCLUSIVE):
        return (
            f"{INCONCLUSIVE} (khoảng tin cậy không chứa 0 nhưng McNemar không đủ: "
            f"{_mcnemar_reason(test)})"
        )
    interval_higher = label_b if item.difference.estimate > 0 else label_a
    test_higher = label_b if test.table.only_b > test.table.only_a else label_a
    if interval_higher != test_higher:
        return f"{INCONCLUSIVE} (khoảng tin cậy và McNemar chỉ về hai phía ngược nhau)"
    return (
        f"{interval_higher} cao hơn (khoảng tin cậy của chênh lệch không chứa 0 và "
        f"McNemar p {_p_text(test.p_value)} < {SIGNIFICANCE_LEVEL})"
    )


def _mcnemar_reason(test: McNemarResult) -> str:
    if test.table.discordant == 0:
        return "không có cặp bất đồng"
    return f"p {_p_text(test.p_value)} >= {SIGNIFICANCE_LEVEL}"


def _p_text(p_value: float) -> str:
    return "< 0.0001" if p_value < MIN_P_SHOWN else f"= {p_value:.4f}"


def _signed(value: float) -> str:
    return f"{value:+.3f}"


def markdown_comparison(comparison: Comparison) -> str:
    a, b = comparison.label_a, comparison.label_b
    settings = comparison.settings
    lines = [
        f"# {comparison.title}",
        "",
        f"A = {a}; B = {b}. Paired {comparison.unit_name}: {comparison.paired_units}.",
        f"Intervals: {settings.level:.0%} percentile bootstrap of B - A over paired "
        f"{comparison.unit_name}, {settings.resamples} resamples, seed {settings.seed}.",
    ]
    lines += [f"Note: {note}" for note in comparison.notes]
    if comparison.differences:
        lines += [
            "",
            "## Paired bootstrap of the difference",
            "",
            "| Metric | A | B | B - A | Interval | Verdict |",
            "|---|---|---|---|---|---|",
        ]
        tests = {item.name: item for item in comparison.mcnemar}
        lines += [
            _difference_row(item, tests.get(item.test or ""), a, b)
            for item in comparison.differences
        ]
    if comparison.mcnemar:
        lines += [
            "",
            "## McNemar exact test (two-sided)",
            "",
            "Counts of units where only A, only B, both or neither succeeded; the verdict of "
            "the metric above combines this test with its interval.",
            "",
            "| Outcome | both | only A | only B | neither | p |",
            "|---|---|---|---|---|---|",
        ]
        lines += [_mcnemar_row(item) for item in comparison.mcnemar]
    if comparison.dropped:
        lines += ["", f"## Left out of the pairing ({len(comparison.dropped)})", ""]
        lines += [f"- {unit.id}: {unit.reason}" for unit in comparison.dropped]
    return "\n".join(lines) + "\n"


def _difference_row(
    item: MetricDifference, test: McNemarResult | None, label_a: str, label_b: str
) -> str:
    interval = item.difference
    return (
        f"| {item.name} | {item.rate_a:.3f} | {item.rate_b:.3f} "
        f"| {_signed(interval.estimate)} "
        f"| [{_signed(interval.low)}, {_signed(interval.high)}] "
        f"| {overall_verdict(item, test, label_a, label_b)} |"
    )


def _mcnemar_row(item: McNemarResult) -> str:
    table = item.table
    p_value = "< 0.0001" if item.p_value < MIN_P_SHOWN else f"{item.p_value:.4f}"
    return (
        f"| {item.name} | {table.both} | {table.only_a} | {table.only_b} | {table.neither} "
        f"| {p_value} |"
    )
