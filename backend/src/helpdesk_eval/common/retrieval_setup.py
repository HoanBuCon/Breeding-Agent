"""What a run needs to retrieve as configured, and what its record says it used.

Shared by the scenario runner and the intake runner: a model-backed mode with a model missing
would silently run as bm25 and the result would be read as the other mode.
"""

from collections.abc import Iterable
from typing import TypedDict

from helpdesk.core.config import Settings
from helpdesk.core.retrieval import RetrievalModels
from helpdesk.services.knowledge.search import missing_models
from helpdesk_eval.common.records import RunMetadata


def require_models(settings: Settings, models: RetrievalModels) -> None:
    missing = missing_models(settings.retrieval_mode, models)
    if missing:
        raise ValueError(
            f"RETRIEVAL_MODE={settings.retrieval_mode} needs the {' and '.join(missing)} model "
            "(uv sync --extra rag, helpdesk-admin fetch-models); the run would silently use bm25"
        )


class RetrievalUsed(TypedDict):
    retrieval_mode: str
    embedder: str | None
    reranker: str | None
    doc_qa_mode: str


def retrieval_fields(settings: Settings, models: RetrievalModels) -> RetrievalUsed:
    """The metadata fields of a run that uses ``models`` in the configured mode."""
    mode = settings.retrieval_mode
    return RetrievalUsed(
        retrieval_mode=mode,
        embedder=models.embedder.name if models.embedder and mode != "bm25" else None,
        reranker=models.reranker.name if models.reranker and mode == "hybrid_rerank" else None,
        doc_qa_mode=settings.doc_qa_mode,
    )


def describe_retrieval(metadata: Iterable[RunMetadata]) -> str:
    """One line for a report; several different setups in one report are all listed."""
    setups = sorted(
        {
            f"{m.retrieval_mode} (embedder {m.embedder or 'none'}, reranker {m.reranker or 'none'})"
            for m in metadata
        }
    )
    return "Retrieval: " + "; ".join(setups) + "."
