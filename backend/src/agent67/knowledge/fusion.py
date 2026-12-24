"""Reciprocal rank fusion (ADR-012): merges rankings without comparing their incompatible scores."""

from collections import defaultdict
from collections.abc import Sequence

RRF_K = 60


def reciprocal_rank_fusion(rankings: Sequence[Sequence[int]]) -> list[tuple[int, float]]:
    """(item, fused score) best first. An item scores ``1 / (RRF_K + rank)`` in every ranking
    that holds it, rank starting at 1. Equal scores keep the smaller item number first, so a
    caller that numbers its items in a fixed order gets a deterministic result."""
    scores: defaultdict[int, float] = defaultdict(float)
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] += 1 / (RRF_K + rank)
    return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))
