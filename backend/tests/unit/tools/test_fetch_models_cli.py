"""``helpdesk-admin fetch-models`` shows what it will download and asks first."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from helpdesk import cli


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


def test_it_downloads_nothing_unless_the_user_agrees(fetched: list[str]) -> None:
    CliRunner().invoke(cli.app, ["fetch-models"], input="n\n")

    assert fetched == []


def test_after_a_yes_it_downloads_each_model_into_the_configured_cache(
    fetched: list[str],
) -> None:
    result = CliRunner().invoke(cli.app, ["fetch-models"], input="y\n")

    assert result.exit_code == 0, result.output
    assert fetched == ["multilingual-e5-small", "mmarco-minilm-l12"]
