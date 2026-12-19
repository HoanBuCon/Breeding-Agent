"""Models that need no download: vectors counted from keywords, scores counted from shared words.

The test decides what is "near" by choosing the concept words, so a test can make a document the
nearest vector on purpose.
"""

from collections.abc import Sequence

from helpdesk.core.retrieval import RetrievalModels
from helpdesk.services.knowledge.normalize import normalize, tokenize

CONSTANT_COMPONENT = 0.01  # keeps a text without any concept from becoming a zero vector


class FakeEmbedder:
    def __init__(self, concepts: Sequence[str], name: str = "fake-embedder/1") -> None:
        self.name = name
        self._concepts = [normalize(concept) for concept in concepts]
        self.query_calls: list[str] = []
        self.passage_calls: list[list[str]] = []

    @property
    def embedded_passages(self) -> list[str]:
        return [text for batch in self.passage_calls for text in batch]

    def _vector(self, text: str) -> list[float]:
        normalised = normalize(text)
        return [float(normalised.count(c)) for c in self._concepts] + [CONSTANT_COMPONENT]

    def embed_query(self, text: str) -> list[float]:
        self.query_calls.append(text)
        return self._vector(text)

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        self.passage_calls.append(list(texts))
        return [self._vector(text) for text in texts]


class FakeReranker:
    """Score = number of query words found in the passage, plus a boost per marker."""

    def __init__(self, name: str = "fake-reranker/1", boosts: dict[str, float] | None = None):
        self.name = name
        self._boosts = boosts or {}
        self.calls: list[tuple[str, list[str]]] = []

    @property
    def received_passages(self) -> list[str]:
        return [passage for _, passages in self.calls for passage in passages]

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        self.calls.append((query, list(passages)))
        wanted = set(tokenize(query))
        return [
            float(len(wanted & set(tokenize(passage))))
            + sum(boost for marker, boost in self._boosts.items() if marker in passage)
            for passage in passages
        ]


def fake_models(
    concepts: Sequence[str] = ("vpn", "luong", "mat khau"), *, rerank: bool = True
) -> tuple[RetrievalModels, FakeEmbedder, FakeReranker]:
    embedder = FakeEmbedder(concepts)
    reranker = FakeReranker()
    return RetrievalModels(embedder, reranker if rerank else None), embedder, reranker
