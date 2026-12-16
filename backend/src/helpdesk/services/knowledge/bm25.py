"""Okapi BM25 over a candidate set (FR-DOC-04, ADR-015).

Pure arithmetic with no database access: document frequency and average length are computed
from the documents handed in, so the caller decides what the statistics may depend on. The
caller passes only chunks the requester may see (BR-19, ADR-017 item 8), which keeps the scores
free of any trace of documents outside that scope.
"""

import math
from collections import Counter
from collections.abc import Sequence

BM25_K1 = 1.5
BM25_B = 0.75


def rank(query_terms: Sequence[str], documents: Sequence[Sequence[str]]) -> list[tuple[int, float]]:
    """(index, score) of documents matching at least one term, best first.

    Equal scores keep input order, so a caller that sorts its candidates gets a deterministic
    ranking.
    """
    terms = list(dict.fromkeys(query_terms))
    if not terms or not documents:
        return []
    frequencies = [Counter(document) for document in documents]
    average_length = sum(len(document) for document in documents) / len(documents)
    if average_length == 0:
        return []
    idf = {term: _idf(term, frequencies) for term in terms}
    scored = [
        (index, _score(terms, idf, counts, len(document), average_length))
        for index, (document, counts) in enumerate(zip(documents, frequencies, strict=True))
    ]
    return sorted(((i, s) for i, s in scored if s > 0), key=lambda pair: -pair[1])


def _idf(term: str, frequencies: Sequence[Counter[str]]) -> float:
    containing = sum(1 for counts in frequencies if term in counts)
    total = len(frequencies)
    return math.log(1 + (total - containing + 0.5) / (containing + 0.5))


def _score(
    terms: Sequence[str],
    idf: dict[str, float],
    counts: Counter[str],
    length: int,
    average_length: float,
) -> float:
    length_norm = 1 - BM25_B + BM25_B * length / average_length
    return sum(
        idf[term] * counts[term] * (BM25_K1 + 1) / (counts[term] + BM25_K1 * length_norm)
        for term in terms
        if counts[term]
    )
