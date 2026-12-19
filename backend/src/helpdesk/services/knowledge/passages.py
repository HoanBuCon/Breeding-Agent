"""The text each retrieval stage sees for a chunk, built in one place so stages cannot drift apart.

The document title is part of it: a question often names the document ("quy trinh VPN") while
the chunk itself never repeats the name.
"""

from helpdesk.services.knowledge.normalize import normalize


def search_text(title: str, heading_path: str, text: str) -> str:
    """Stored in ``document_chunks.text_norm`` and tokenised by BM25."""
    return normalize(f"{title} {heading_path} {text}")


def passage_text(title: str, heading_path: str, text: str) -> str:
    """What the embedder and the reranker read (ADR-019)."""
    return f"{title} > {heading_path}\n{text}"
