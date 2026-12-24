"""Registry, cache lookup and loading rules of the ONNX models; no model is loaded here."""

import logging
import socket
from pathlib import Path

import pytest

from helpdesk.core.config import Settings
from helpdesk.services.knowledge.onnx_models import (
    EMBEDDING_MODELS,
    ModelUnavailable,
    OnnxEmbedder,
    fetch_files,
    find_files,
    load_retrieval_models,
)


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
