"""What the retrieval pipeline needs from embedding and reranking models (ADR-012, ADR-019).

Only the contracts live here, so the product code depends on them and not on onnxruntime.
Implementations are in ``services/knowledge/onnx_models.py``; tests use fakes.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


class Embedder(Protocol):
    @property
    def name(self) -> str:
        """Identifies the vectors: model, revision and input format. A stored vector is only
        comparable with a query vector of the same name."""
        ...

    def embed_query(self, text: str) -> list[float]: ...

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]: ...


class Reranker(Protocol):
    @property
    def name(self) -> str: ...

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        """One relevance score per passage, in input order; higher is better."""
        ...


@dataclass(frozen=True, slots=True)
class RetrievalModels:
    """Loaded models; ``None`` means not available (the search falls back, FR-DOC-07)."""

    embedder: Embedder | None = None
    reranker: Reranker | None = None
