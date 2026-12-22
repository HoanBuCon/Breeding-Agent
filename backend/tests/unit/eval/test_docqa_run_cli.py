"""``helpdesk-eval docqa`` refuses what it must before any model is called."""

import pytest
from typer.testing import CliRunner

from helpdesk_eval.cli import app

QUESTION = (
    '{"id": "DQ-001", "split": "dev", "question": "Hỏi gì đó?", "persona": null, '
    '"label": "unanswerable", "gold": [], "key_points": [], "tags": [], "note": null}\n'
)


def test_the_test_split_needs_the_flag_before_anything_is_read(tmp_path) -> None:
    result = CliRunner().invoke(app, ["docqa", "--split", "test", "--dataset-dir", str(tmp_path)])

    assert result.exit_code == 2
    assert "allow-test-split" in result.output


def test_an_unknown_mode_is_refused(tmp_path) -> None:
    result = CliRunner().invoke(app, ["docqa", "--mode", "two_pass"])

    assert result.exit_code == 2
    assert "unknown mode" in result.output


@pytest.mark.db
def test_a_judge_of_the_agent_model_is_refused(tmp_path, monkeypatch, settings) -> None:
    (tmp_path / "dev.jsonl").write_text(QUESTION, encoding="utf-8")
    monkeypatch.setenv("JUDGE_MODEL", settings.llm_model)
    monkeypatch.setenv("JUDGE_BASE_URL", "https://judge.example/v1")
    monkeypatch.setenv("JUDGE_API_KEY", "k")

    result = CliRunner().invoke(app, ["docqa", "--dataset-dir", str(tmp_path)])

    assert result.exit_code == 2
    assert "another" in result.output
