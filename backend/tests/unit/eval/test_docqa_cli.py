"""Every evaluation command keeps the test split closed without the explicit flag."""

from typer.testing import CliRunner

from helpdesk_eval.cli import app


def test_the_test_split_needs_the_flag_before_anything_is_read(tmp_path) -> None:
    for arguments in (
        ["docqa-retrieval", "--split", "test", "--results-dir", str(tmp_path)],
        ["docqa", "--split", "test", "--dataset-dir", str(tmp_path)],
        ["intake", "--split", "test", "--dataset-dir", str(tmp_path)],
    ):
        result = CliRunner().invoke(app, arguments)

        assert result.exit_code == 2, arguments[0]
        assert "allow-test-split" in result.output
    assert not any(tmp_path.iterdir())
