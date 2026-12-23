"""The deterministic steps over retrieved passages: merging, grading and expanding them.

Order never depends on which parallel search finished first: passages are read idea by idea, and
within an idea by rank and round.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from itertools import zip_longest

from helpdesk.services.knowledge.search import SearchHit

# An idea has evidence when one of its passages reaches the threshold of the last scoring stage
# that can tell relevant from irrelevant. Chosen on D3 dev, retrieval level (HO-024).
# Raw BM25 (bm25 and hybrid, whose fused score is only a rank): every answerable question scored
# at least 14.0, 4 of 6 unanswerable ones at most 10.4.
BM25_EVIDENCE_SCORE = 12.0
# Cross-encoder logit (hybrid_rerank): 16 of 16 answerable questions with their gold passage
# scored above -3.8, 5 of 6 unanswerable ones at most -3.9.
RERANK_EVIDENCE_SCORE = -4.0

MAX_EXPANDED_SECTIONS = 3  # only the best passages are worth their whole section
# Caps on what ``expand`` adds, so long sections cannot use up the turn's token budget
MAX_CONTEXT_PASSAGES = 20
MAX_CONTEXT_CHARS = 12_000

SectionReader = Callable[[SearchHit], list[SearchHit]]


@dataclass(frozen=True, slots=True)
class SearchRecord:
    """One query sent to retrieval. ``round`` 0 is the first search of an idea."""

    idea: int
    round: int
    query: str
    mode: str  # the retrieval mode that really ran
    hits: list[SearchHit]


def is_evidence(hit: SearchHit) -> bool:
    if hit.rerank is not None:
        return hit.rerank >= RERANK_EVIDENCE_SCORE
    return hit.bm25 is not None and hit.bm25 >= BM25_EVIDENCE_SCORE


def without_evidence(records: list[SearchRecord], ideas: int) -> list[int]:
    found = {record.idea for record in records if any(map(is_evidence, record.hits))}
    return [idea for idea in range(ideas) if idea not in found]


def passages_by_idea(records: list[SearchRecord], ideas: int, top_k: int) -> list[list[SearchHit]]:
    """Each idea's best ``top_k`` distinct passages over all its searches."""
    return [_best([r for r in records if r.idea == idea], top_k) for idea in range(ideas)]


def _best(records: list[SearchRecord], top_k: int) -> list[SearchHit]:
    if len(records) == 1:
        return records[0].hits[:top_k]
    # Passages that are evidence first, so a later search cannot be pushed out by earlier weak
    # ones; then by rank, newer search first.
    ranked = sorted(
        (
            (not is_evidence(hit), rank, -record.round, hit)
            for record in records
            for rank, hit in enumerate(record.hits)
        ),
        key=lambda item: item[:3],
    )
    return _distinct([item[3] for item in ranked])[:top_k]


def merge(by_idea: list[list[SearchHit]]) -> list[SearchHit]:
    """Ordered by idea then rank; a passage found for two ideas is listed once."""
    return _distinct([hit for hits in by_idea for hit in hits])


def best_first(by_idea: list[list[SearchHit]]) -> list[SearchHit]:
    """Every idea's first passage before any idea's second."""
    return _distinct([hit for rank in zip_longest(*by_idea) for hit in rank if hit is not None])


def expand(
    passages: list[SearchHit], anchors: list[SearchHit], read_section: SectionReader
) -> list[SearchHit]:
    """``passages`` with the sections of the best ``anchors`` put in whole, at the anchor's place.

    A section that does not fit the caps is left as retrieved. ``read_section`` must apply the
    requester's document rights: what it returns is shown to the model.
    """
    context = list(passages)
    sections: set[tuple[str, str]] = set()
    for anchor in anchors:
        section = (anchor.document_code, anchor.heading)
        if section in sections:
            continue
        if len(sections) == MAX_EXPANDED_SECTIONS:
            break
        sections.add(section)
        context = _with_section(context, anchor, read_section(anchor))
    return context


def _with_section(
    context: list[SearchHit], anchor: SearchHit, section: list[SearchHit]
) -> list[SearchHit]:
    present = {hit.ref: hit for hit in context}
    if anchor.ref not in {hit.ref for hit in section}:
        return context
    # Kept passages keep their stage scores; an added one carries the anchor's score only
    whole = [present.get(hit.ref) or replace(hit, score=anchor.score) for hit in section]
    refs = {hit.ref for hit in whole}
    position = next(i for i, hit in enumerate(context) if hit.ref in refs)
    rest = [hit for hit in context if hit.ref not in refs]
    expanded = [*rest[:position], *whole, *rest[position:]]
    if len(expanded) == len(context):
        return context
    too_long = sum(len(hit.text) for hit in expanded) > MAX_CONTEXT_CHARS
    return context if too_long or len(expanded) > MAX_CONTEXT_PASSAGES else expanded


def _distinct(hits: list[SearchHit]) -> list[SearchHit]:
    first: dict[str, SearchHit] = {}
    for hit in hits:
        first.setdefault(hit.ref, hit)
    return list(first.values())
