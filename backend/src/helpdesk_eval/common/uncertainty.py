"""Uncertainty of evaluation rates and paired comparison of two runs (EVALUATION_PLAN section 4).

Pure standard-library code. Intervals are percentile bootstrap intervals that resample the unit
of analysis (a scenario with all its repeats, a sample, a question), because the units, not the
individual runs, are what the sample size is made of. Randomness comes from a local
``random.Random(seed)`` and the seed is part of every result, so a report can be reproduced.
"""

import math
import random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

DEFAULT_RESAMPLES = 10_000
DEFAULT_CONFIDENCE_LEVEL = 0.95
DEFAULT_BOOTSTRAP_SEED = 20261221
SIGNIFICANCE_LEVEL = 0.05


@dataclass(frozen=True, slots=True)
class BootstrapSettings:
    seed: int = DEFAULT_BOOTSTRAP_SEED
    resamples: int = DEFAULT_RESAMPLES
    level: float = DEFAULT_CONFIDENCE_LEVEL


DEFAULT_SETTINGS = BootstrapSettings()


@dataclass(frozen=True, slots=True)
class Interval:
    """``estimate`` is the statistic on the observed units; ``units`` how many were resampled."""

    estimate: float
    low: float
    high: float
    level: float
    resamples: int
    seed: int
    units: int

    @property
    def contains_zero(self) -> bool:
        return self.low <= 0 <= self.high


def bootstrap_interval[U](
    units: Sequence[U],
    statistic: Callable[[Sequence[U]], float],
    settings: BootstrapSettings = DEFAULT_SETTINGS,
) -> Interval | None:
    """Percentile interval of ``statistic`` over resamples of ``units`` drawn with replacement.
    None when there are no units. With a single unit every resample is identical, so the
    interval has zero width and says nothing; callers show ``units`` next to it."""
    if not units:
        return None
    generator = random.Random(settings.seed)  # noqa: S311 - statistics, not security
    count = len(units)
    values = sorted(statistic(generator.choices(units, k=count)) for _ in range(settings.resamples))
    tail = (1 - settings.level) / 2
    low_index = math.floor(settings.resamples * tail)
    high_index = math.ceil(settings.resamples * (1 - tail)) - 1
    return Interval(
        estimate=statistic(units),
        low=values[low_index],
        high=values[high_index],
        level=settings.level,
        resamples=settings.resamples,
        seed=settings.seed,
        units=count,
    )


def mean_of(values: Sequence[float]) -> float:
    return sum(values) / len(values)


def interval_note(settings: BootstrapSettings) -> str:
    return (
        f"Intervals in brackets: {settings.level:.0%} percentile bootstrap, "
        f"{settings.resamples} resamples, seed {settings.seed}."
    )


@dataclass(frozen=True, slots=True)
class Ratio:
    numerator: float
    denominator: float
    interval: Interval | None = None

    @property
    def value(self) -> float | None:
        return self.numerator / self.denominator if self.denominator else None


def pooled_ratio(
    units: Sequence[Sequence[tuple[float, float]]],
    settings: BootstrapSettings = DEFAULT_SETTINGS,
) -> Ratio:
    """Sum of numerators over sum of denominators. Each unit holds the (numerator, denominator)
    of its runs and is resampled whole; a unit without any is left out."""

    def value(sample: Sequence[Sequence[tuple[float, float]]]) -> float:
        parts = [part for unit in sample for part in unit]
        return sum(n for n, _ in parts) / sum(d for _, d in parts)

    usable = [unit for unit in units if any(d for _, d in unit)]
    if not usable:
        return Ratio(0, 0)
    # A resample that draws only zero denominators cannot happen: such units were dropped
    return Ratio(
        sum(n for unit in usable for n, _ in unit),
        sum(d for unit in usable for _, d in unit),
        bootstrap_interval(usable, value, settings),
    )


def paired_difference_interval[A, B](
    pairs: Sequence[tuple[A, B]],
    metric_a: Callable[[Sequence[A]], float],
    metric_b: Callable[[Sequence[B]], float],
    settings: BootstrapSettings = DEFAULT_SETTINGS,
) -> Interval | None:
    """Interval of ``metric_b - metric_a`` where each resample draws whole pairs, so the
    correlation between the two runs on the same unit is kept."""

    def difference(sample: Sequence[tuple[A, B]]) -> float:
        return metric_b([b for _, b in sample]) - metric_a([a for a, _ in sample])

    return bootstrap_interval(pairs, difference, settings)


@dataclass(frozen=True, slots=True)
class McNemarTable:
    both: int
    only_a: int
    only_b: int
    neither: int

    @property
    def discordant(self) -> int:
        return self.only_a + self.only_b

    @property
    def pairs(self) -> int:
        return self.both + self.discordant + self.neither


def mcnemar_table(outcomes: Sequence[tuple[bool, bool]]) -> McNemarTable:
    """``outcomes`` are (success in A, success in B) per unit."""
    return McNemarTable(
        both=sum(a and b for a, b in outcomes),
        only_a=sum(a and not b for a, b in outcomes),
        only_b=sum(b and not a for a, b in outcomes),
        neither=sum(not a and not b for a, b in outcomes),
    )


def mcnemar_exact_p(only_a: int, only_b: int) -> float:
    """Two-sided exact McNemar p-value: twice the lower binomial tail of the discordant pairs
    under p = 1/2, capped at 1. It is 1.0 when there are no discordant pairs, which means the
    test has no information, not that the runs were shown to be equal."""
    discordant = only_a + only_b
    smaller = min(only_a, only_b)
    tail = sum(math.comb(discordant, index) for index in range(smaller + 1))
    return min(1.0, 2 * tail / 2**discordant)


@dataclass(frozen=True, slots=True)
class DroppedUnit:
    id: str
    reason: str


@dataclass(frozen=True, slots=True)
class Pairing[A, B]:
    pairs: tuple[tuple[str, A, B], ...]
    dropped: tuple[DroppedUnit, ...]


def pair_units[A, B](
    side_a: Mapping[str, A],
    side_b: Mapping[str, B],
    *,
    excluded_a: Mapping[str, str],
    excluded_b: Mapping[str, str],
) -> Pairing[A, B]:
    """Units usable on both sides, in id order. A unit usable on one side only is dropped and
    listed with the reason it is unusable on the other (``excluded_*``), or ``absent``."""
    dropped = [
        DroppedUnit(unit, _reason(unit, excluded_b, "B"))
        for unit in sorted(side_a.keys() - side_b.keys())
    ]
    dropped += [
        DroppedUnit(unit, _reason(unit, excluded_a, "A"))
        for unit in sorted(side_b.keys() - side_a.keys())
    ]
    common = sorted(side_a.keys() & side_b.keys())
    return Pairing(tuple((unit, side_a[unit], side_b[unit]) for unit in common), tuple(dropped))


def _reason(unit: str, excluded: Mapping[str, str], side: str) -> str:
    if unit in excluded:
        return f"{excluded[unit]} in {side}"
    return f"absent from {side}"
