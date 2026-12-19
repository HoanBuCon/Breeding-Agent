"""``helpdesk-admin fetch-models`` shows what it will download and asks first."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from helpdesk import cli
from helpdesk.services.knowledge.onnx_models import ModelUnavailable


@pytest.fixture
def fetched(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[str]:
    for name, value in {
        "DB_ADMIN_PASSWORD": "x",
        "DB_OWNER_PASSWORD": "x",
        "DB_APP_PASSWORD": "x",
        "APP_SECRET_KEY": "k" * 32,
        "EMBEDDING_MODEL": "multilingual-e5-small",
        "RERANKER_MODEL": "mmarco-minilm-l12",
        "HF_HOME": str(tmp_path),
        "RETRIEVAL_MODE": "bm25",
    }.items():
        monkeypatch.setenv(name, value)
    calls: list[str] = []

    def fake_fetch(spec, cache):
        calls.append(spec.key)
        assert cache == tmp_path / "hub"
        return [tmp_path / spec.key]

    monkeypatch.setattr(cli, "fetch_files", fake_fetch)
    return calls


def test_it_lists_repo_file_and_size_of_both_configured_models_whatever_the_mode(
    fetched: list[str],
) -> None:
    result = CliRunner().invoke(cli.app, ["fetch-models"], input="n\n")

    assert result.exit_code != 0
    assert "intfloat/multilingual-e5-small" in result.output
    assert "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1" in result.output
    assert "onnx/model.onnx (470 MB)" in result.output


def test_it_downloads_nothing_unless_the_user_agrees(fetched: list[str]) -> None:
    CliRunner().invoke(cli.app, ["fetch-models"], input="n\n")

    assert fetched == []


def test_after_a_yes_it_downloads_each_model_into_the_configured_cache(
    fetched: list[str],
) -> None:
    result = CliRunner().invoke(cli.app, ["fetch-models"], input="y\n")

    assert result.exit_code == 0, result.output
    assert fetched == ["multilingual-e5-small", "mmarco-minilm-l12"]


def test_the_yes_flag_skips_the_question(fetched: list[str]) -> None:
    result = CliRunner().invoke(cli.app, ["fetch-models", "--yes"])

    assert result.exit_code == 0, result.output
    assert len(fetched) == 2


def test_a_missing_package_is_reported_with_the_fix_and_exit_code_2(
    fetched: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(spec, cache):
        raise ModelUnavailable("huggingface_hub is not installed (uv sync --extra rag)")

    monkeypatch.setattr(cli, "fetch_files", refuse)

    result = CliRunner().invoke(cli.app, ["fetch-models", "--yes"])

    assert result.exit_code == 2
    assert "uv sync --extra rag" in result.output
