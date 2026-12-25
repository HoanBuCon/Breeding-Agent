# pyright: reportMissingImports=false
# (the rag packages are optional, and CI type-checks without them)
"""Local embedding and reranking with ONNX Runtime, no PyTorch (ADR-012, ADR-019).

The only module that imports ``onnxruntime``, ``tokenizers``, ``numpy`` and ``huggingface_hub``:
they live in the optional ``rag`` dependency group, so each import happens inside a function and
a missing package becomes ``ModelUnavailable`` with the command that fixes it.

Serving never touches the network: files are looked up in the local Hugging Face cache only.
``fetch_files`` is the one function that downloads, and only ``helpdesk-admin fetch-models``
calls it. Every model is pinned to a revision (a commit hash), so the bytes are the ones that
were measured.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from helpdesk.core.config import (
    AgentSettings,
    EmbeddingModelName,
    RerankerModelName,
    RetrievalModeName,
)
from helpdesk.core.retrieval import Embedder, Reranker, RetrievalModels

logger = logging.getLogger(__name__)

# Part of the embedder name: change it whenever prefixes, pooling or truncation change, so the
# vectors stored with the old format stop matching and are recomputed.
INPUT_FORMAT_VERSION = "f1"
MAX_TOKENS = 512
INTRA_OP_THREADS = 4
PAD_TOKEN = "<pad>"  # noqa: S105 - a vocabulary entry, not a secret
PAD_TOKEN_ID = 1  # XLM-RoBERTa vocabulary, shared by every model below
QUERY_PREFIX = "query: "  # required by the e5 models
PASSAGE_PREFIX = "passage: "
EMBED_BATCH_SIZE = 8
# Dynamic int8 quantisation makes a score depend on the other items of the batch, so the
# reranker scores one pair at a time.
RERANK_BATCH_SIZE = 1
TOKENIZER_FILE = "tokenizer.json"
_REVISION_CHARS = 7
FIX_HINT = "uv sync --extra rag, then helpdesk-admin fetch-models"


class ModelUnavailable(Exception):
    """The package or the files of a model are missing; the message names the fix."""


@dataclass(frozen=True, slots=True)
class ModelFile:
    name: str
    size_bytes: int  # expected size, checked after a download


@dataclass(frozen=True, slots=True)
class ModelSpec:
    key: str
    repo: str
    revision: str
    onnx: ModelFile
    tokenizer: ModelFile

    @property
    def files(self) -> tuple[ModelFile, ModelFile]:
        return (self.onnx, self.tokenizer)

    @property
    def label(self) -> str:
        return f"{self.key}@{self.revision[:_REVISION_CHARS]}"


_E5_BASE_REVISION = "d128750597153bb5987e10b1c3493a34e5a4502a"
_E5_SMALL_REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
_MMARCO_REVISION = "1427fd652930e4ba29e8149678df786c240d8825"
_MMARCO_REPO = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
_MMARCO_TOKENIZER = ModelFile(TOKENIZER_FILE, 17_082_660)

EMBEDDING_MODELS: dict[EmbeddingModelName, ModelSpec] = {
    # fp32: its int8 file retrieved clearly worse
    "multilingual-e5-base": ModelSpec(
        "multilingual-e5-base",
        "intfloat/multilingual-e5-base",
        _E5_BASE_REVISION,
        ModelFile("onnx/model.onnx", 1_110_059_084),
        ModelFile(TOKENIZER_FILE, 17_082_660),
    ),
    "multilingual-e5-small": ModelSpec(
        "multilingual-e5-small",
        "intfloat/multilingual-e5-small",
        _E5_SMALL_REVISION,
        ModelFile("onnx/model.onnx", 470_268_510),
        ModelFile(TOKENIZER_FILE, 17_082_730),
    ),
}

RERANKER_MODELS: dict[RerankerModelName, ModelSpec] = {
    "mmarco-minilm-l12-int8": ModelSpec(
        "mmarco-minilm-l12-int8",
        _MMARCO_REPO,
        _MMARCO_REVISION,
        ModelFile("onnx/model_qint8_avx512_vnni.onnx", 118_620_017),
        _MMARCO_TOKENIZER,
    ),
    "mmarco-minilm-l12": ModelSpec(
        "mmarco-minilm-l12",
        _MMARCO_REPO,
        _MMARCO_REVISION,
        ModelFile("onnx/model.onnx", 470_883_696),
        _MMARCO_TOKENIZER,
    ),
}


def configured_specs(
    settings: AgentSettings, mode: RetrievalModeName | None = None
) -> list[ModelSpec]:
    """Models ``mode`` (default: the setting) needs; none for bm25."""
    mode = mode or settings.retrieval_mode
    specs: list[ModelSpec] = []
    if mode != "bm25":
        specs.append(EMBEDDING_MODELS[settings.embedding_model])
    if mode == "hybrid_rerank":
        specs.append(RERANKER_MODELS[settings.reranker_model])
    return specs


def cache_dir(settings: AgentSettings) -> Path | None:
    """The Hugging Face hub folder under ``HF_HOME``; None leaves the library default."""
    return settings.hf_home / "hub" if settings.hf_home else None


def _hub() -> Any:
    try:
        import huggingface_hub
    except ImportError as error:
        raise ModelUnavailable(f"huggingface_hub is not installed ({FIX_HINT})") from error
    return huggingface_hub


def find_files(spec: ModelSpec, cache: Path | None) -> dict[str, Path]:
    """Local paths of the model files; raises ``ModelUnavailable`` when one is not cached."""
    hub = _hub()
    found: dict[str, Path] = {}
    for file in spec.files:
        try:
            path = hub.hf_hub_download(
                spec.repo,
                file.name,
                revision=spec.revision,
                cache_dir=cache,
                local_files_only=True,
            )
        except hub.errors.LocalEntryNotFoundError as error:
            raise ModelUnavailable(
                f"{spec.label}: {file.name} is not in the local cache ({FIX_HINT})"
            ) from error
        found[file.name] = Path(str(path))
    return found


def fetch_files(spec: ModelSpec, cache: Path | None) -> list[Path]:
    """Download the files of ``spec`` at its pinned revision and check their sizes."""
    hub = _hub()
    import httpx  # a dependency of huggingface_hub

    paths: list[Path] = []
    for file in spec.files:
        try:
            path = Path(
                str(
                    hub.hf_hub_download(
                        spec.repo, file.name, revision=spec.revision, cache_dir=cache
                    )
                )
            )
        except (OSError, httpx.HTTPError, hub.errors.HfHubHTTPError) as error:
            raise ModelUnavailable(
                f"{spec.label}: {file.name} could not be downloaded ({type(error).__name__})"
            ) from error
        if path.stat().st_size != file.size_bytes:
            raise ModelUnavailable(f"{spec.label}: {file.name} has an unexpected size")
        paths.append(path)
    return paths


def load_embedder(settings: AgentSettings) -> Embedder:
    return _open_embedder(EMBEDDING_MODELS[settings.embedding_model], cache_dir(settings))


# One copy per process: a server that rebuilds the demo database embeds with the model it answers
# with, instead of loading another one.
@lru_cache(maxsize=1)
def _open_embedder(spec: ModelSpec, cache: Path | None) -> Embedder:
    files = find_files(spec, cache)
    return OnnxEmbedder(spec, files[spec.onnx.name], files[spec.tokenizer.name])


@lru_cache(maxsize=1)
def _open_reranker(spec: ModelSpec, cache: Path | None) -> Reranker:
    files = find_files(spec, cache)
    return OnnxReranker(spec, files[spec.onnx.name], files[spec.tokenizer.name])


def load_reranker(settings: AgentSettings) -> Reranker:
    return _open_reranker(RERANKER_MODELS[settings.reranker_model], cache_dir(settings))


def load_retrieval_models(
    settings: AgentSettings, mode: RetrievalModeName | None = None
) -> RetrievalModels:
    """Loads only what ``mode`` (default: ``RETRIEVAL_MODE``) needs. A slot that cannot be
    loaded stays None and one warning names the fix, so the search falls back (FR-DOC-07)."""
    mode = mode or settings.retrieval_mode
    embedder: Embedder | None = None
    reranker: Reranker | None = None
    problems: list[str] = []
    if mode != "bm25":
        try:
            embedder = load_embedder(settings)
        except ModelUnavailable as error:
            problems.append(str(error))
    if mode == "hybrid_rerank":
        try:
            reranker = load_reranker(settings)
        except ModelUnavailable as error:
            problems.append(str(error))
    if problems:
        logger.warning(
            "retrieval mode %s cannot use all its models and falls back to bm25: %s",
            mode,
            "; ".join(problems),
        )
    return RetrievalModels(embedder, reranker)


class _OnnxModel:
    """An ONNX graph and its tokenizer, on the CPU with a fixed thread count."""

    def __init__(self, spec: ModelSpec, onnx_path: Path, tokenizer_path: Path) -> None:
        try:
            import numpy
            import onnxruntime
            from tokenizers import Tokenizer
        except ImportError as error:
            raise ModelUnavailable(f"a package of the rag group is missing ({FIX_HINT})") from error
        onnxruntime.disable_telemetry_events()
        self._numpy = numpy
        self._tokenizer = Tokenizer.from_file(str(tokenizer_path))
        self._tokenizer.enable_truncation(MAX_TOKENS)
        self._tokenizer.enable_padding(pad_id=PAD_TOKEN_ID, pad_token=PAD_TOKEN)
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = INTRA_OP_THREADS
        self._session = onnxruntime.InferenceSession(
            str(onnx_path), options, providers=["CPUExecutionProvider"]
        )
        self._wants_token_types = "token_type_ids" in {i.name for i in self._session.get_inputs()}
        self._spec = spec

    def _run(self, inputs: Sequence[Any]) -> tuple[Any, Any]:
        """(output, attention mask) for one batch of texts or (query, passage) pairs."""
        numpy = self._numpy
        encodings = self._tokenizer.encode_batch(list(inputs))
        feed = {
            "input_ids": numpy.array([e.ids for e in encodings], dtype=numpy.int64),
            "attention_mask": numpy.array([e.attention_mask for e in encodings], dtype=numpy.int64),
        }
        if self._wants_token_types:
            feed["token_type_ids"] = numpy.zeros_like(feed["input_ids"])
        return self._session.run(None, feed)[0], feed["attention_mask"]


class OnnxEmbedder(_OnnxModel):
    """multilingual-e5: mean pooling over the tokens, then L2 normalisation."""

    def __init__(self, spec: ModelSpec, onnx_path: Path, tokenizer_path: Path) -> None:
        super().__init__(spec, onnx_path, tokenizer_path)
        self.name = f"{spec.label}/{INPUT_FORMAT_VERSION}"

    def embed_query(self, text: str) -> list[float]:
        return self._embed([QUERY_PREFIX + text])[0]

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), EMBED_BATCH_SIZE):
            batch = [PASSAGE_PREFIX + text for text in texts[start : start + EMBED_BATCH_SIZE]]
            vectors.extend(self._embed(batch))
        return vectors

    def _embed(self, texts: list[str]) -> list[list[float]]:
        numpy = self._numpy
        hidden, mask = self._run(texts)
        weights = mask[:, :, None].astype(hidden.dtype)
        pooled = (hidden * weights).sum(axis=1) / weights.sum(axis=1)
        normalised = pooled / numpy.linalg.norm(pooled, axis=1, keepdims=True)
        return normalised.astype(numpy.float32).tolist()


class OnnxReranker(_OnnxModel):
    """A cross-encoder: one relevance logit per (query, passage) pair."""

    def __init__(self, spec: ModelSpec, onnx_path: Path, tokenizer_path: Path) -> None:
        super().__init__(spec, onnx_path, tokenizer_path)
        self.name = f"{spec.label}/{INPUT_FORMAT_VERSION}"

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        scores: list[float] = []
        for start in range(0, len(passages), RERANK_BATCH_SIZE):
            pairs = [(query, p) for p in passages[start : start + RERANK_BATCH_SIZE]]
            logits, _ = self._run(pairs)
            scores.extend(float(row[0]) for row in logits)
        return scores
