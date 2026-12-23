"""The D3 retrieval command keeps the test split closed and refuses unknown modes."""

import pytest
from typer.testing import CliRunner

from helpdesk_eval.cli import app


def test_the_test_split_needs_the_flag(tmp_path) -> None:
    result = CliRunner().invoke(
        app, ["docqa-retrieval", "--split", "test", "--results-dir", str(tmp_path)]
    )

    assert result.exit_code == 2
    assert "allow-test-split" in result.output
    assert not any(tmp_path.iterdir())


@pytest.mark.parametrize(("split", "mode"), [("train", "bm25"), ("dev", "dense")])
def test_an_unknown_split_or_mode_is_refused(tmp_path, split: str, mode: str) -> None:
    result = CliRunner().invoke(
        app, ["docqa-retrieval", "--split", split, "--mode", mode, "--results-dir", str(tmp_path)]
    )

    assert result.exit_code == 2
    assert "unknown" in result.output
