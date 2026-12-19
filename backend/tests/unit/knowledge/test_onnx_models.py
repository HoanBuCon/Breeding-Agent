"""Registry, cache lookup and loading rules of the ONNX models; no model is loaded here."""

import logging
import re
import socket
from pathlib import Path

import pytest
from pydantic import ValidationError

from helpdesk.core.config import Settings
from helpdesk.services.knowledge.onnx_models import (
    EMBEDDING_MODELS,
    RERANKER_MODELS,
    ModelUnavailable,
    OnnxEmbedder,
    cache_dir,
    configured_specs,
    fetch_files,
    find_files,
    load_retrieval_models,
)

COMMIT_HASH = re.compile(r"[0-9a-f]{40}")


@pytest.fixture
def settings_for(tmp_path: Path):
    def make(**changes) -> Settings:
        base = {
            "db_admin_password": "x",
            "db_owner_password": "x",
            "db_app_password": "x",
            "app_secret_key": "k" * 32,
            "hf_home": tmp_path / "empty-cache",
        }
        return Settings(_env_file=None, **{**base, **changes})  # type: ignore[call-arg]

    return make


def test_every_model_is_pinned_to_a_commit_hash() -> None:
    for spec in [*EMBEDDING_MODELS.values(), *RERANKER_MODELS.values()]:
        assert COMMIT_HASH.fullmatch(spec.revision), spec.key


def test_the_default_models_are_the_measured_ones(settings_for) -> None:
    settings = settings_for()

    assert settings.embedding_model == "multilingual-e5-base"
    assert settings.reranker_model == "mmarco-minilm-l12-int8"
    assert EMBEDDING_MODELS["multilingual-e5-base"].onnx.name == "onnx/model.onnx"
    assert RERANKER_MODELS["mmarco-minilm-l12-int8"].onnx.name.endswith("qint8_avx512_vnni.onnx")


def test_a_model_name_outside_the_registry_is_a_settings_error(settings_for) -> None:
    with pytest.raises(ValidationError):
        settings_for(embedding_model="bge-m3")
    with pytest.raises(ValidationError):
        settings_for(reranker_model="ms-marco-english")


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        ("bm25", []),
        ("hybrid", ["multilingual-e5-base"]),
        ("hybrid_rerank", ["multilingual-e5-base", "mmarco-minilm-l12-int8"]),
    ],
)
def test_only_the_models_the_mode_needs_are_listed(settings_for, mode, expected) -> None:
    assert [spec.key for spec in configured_specs(settings_for(retrieval_mode=mode))] == expected


def test_the_cache_folder_is_hub_under_hf_home_or_the_library_default(
    settings_for, tmp_path: Path
) -> None:
    assert cache_dir(settings_for(hf_home=tmp_path)) == tmp_path / "hub"
    assert cache_dir(settings_for(hf_home=None)) is None


def test_bm25_loads_nothing_and_says_nothing(settings_for, caplog) -> None:
    with caplog.at_level(logging.WARNING):
        models = load_retrieval_models(settings_for(retrieval_mode="bm25"))

    assert (models.embedder, models.reranker) == (None, None)
    assert caplog.records == []


def test_missing_files_leave_the_slots_empty_with_one_warning_naming_the_fix(
    settings_for, caplog
) -> None:
    with caplog.at_level(logging.WARNING):
        models = load_retrieval_models(settings_for(retrieval_mode="hybrid_rerank"))

    assert (models.embedder, models.reranker) == (None, None)
    assert len(caplog.records) == 1
    assert "uv sync --extra rag" in caplog.text
    assert "helpdesk-admin fetch-models" in caplog.text


def test_looking_for_files_never_uses_the_network(settings_for, monkeypatch) -> None:
    pytest.importorskip("huggingface_hub")

    def refuse(*args, **kwargs):
        raise AssertionError("the network was used while loading models")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)

    with pytest.raises(ModelUnavailable, match="not in the local cache"):
        find_files(EMBEDDING_MODELS["multilingual-e5-base"], settings_for().hf_home)


def test_lookup_asks_the_hub_library_for_local_files_only(monkeypatch, tmp_path: Path) -> None:
    hub = pytest.importorskip("huggingface_hub")
    seen: list[dict] = []

    def fake_download(repo, filename, **kwargs):
        seen.append({"repo": repo, "filename": filename, **kwargs})
        return str(tmp_path / filename.replace("/", "_"))

    monkeypatch.setattr(hub, "hf_hub_download", fake_download)
    spec = EMBEDDING_MODELS["multilingual-e5-base"]

    find_files(spec, None)

    assert len(seen) == 2
    assert all(call["local_files_only"] is True for call in seen)
    assert all(call["revision"] == spec.revision for call in seen)


def test_a_download_failure_is_one_clear_error_not_a_traceback(monkeypatch, tmp_path) -> None:
    hub = pytest.importorskip("huggingface_hub")
    httpx = pytest.importorskip("httpx")

    def offline(*args, **kwargs):
        raise httpx.ConnectError("no network")

    monkeypatch.setattr(hub, "hf_hub_download", offline)

    with pytest.raises(ModelUnavailable, match="could not be downloaded"):
        fetch_files(EMBEDDING_MODELS["multilingual-e5-small"], tmp_path)


def test_a_downloaded_file_of_the_wrong_size_is_rejected(monkeypatch, tmp_path) -> None:
    hub = pytest.importorskip("huggingface_hub")
    short = tmp_path / "short.bin"
    short.write_bytes(b"x")
    monkeypatch.setattr(hub, "hf_hub_download", lambda *args, **kwargs: str(short))

    with pytest.raises(ModelUnavailable, match="unexpected size"):
        fetch_files(EMBEDDING_MODELS["multilingual-e5-small"], tmp_path)


def test_queries_and_passages_get_the_prefixes_the_e5_models_were_trained_with() -> None:
    # A missing prefix raises nothing and only makes the search quietly worse
    seen: list[str] = []

    class Recording(OnnxEmbedder):
        def __init__(self) -> None: ...

        def _embed(self, texts: list[str]) -> list[list[float]]:
            seen.extend(texts)
            return [[1.0] for _ in texts]

    Recording().embed_query("quên mật khẩu")
    Recording().embed_passages(["Đặt lại ở cổng."])

    assert seen == ["query: quên mật khẩu", "passage: Đặt lại ở cổng."]
