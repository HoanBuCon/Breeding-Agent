"""The test split of the intake benchmark stays closed without the explicit flag."""

from typer.testing import CliRunner

from helpdesk_eval.cli import app


def test_the_test_split_needs_the_flag_before_anything_is_read(tmp_path) -> None:
    result = CliRunner().invoke(app, ["intake", "--split", "test", "--dataset-dir", str(tmp_path)])

    assert result.exit_code == 2
    assert "allow-test-split" in result.output


def test_an_empty_selection_is_refused(tmp_path) -> None:
    (tmp_path / "dev.jsonl").write_text("", encoding="utf-8")

    result = CliRunner().invoke(app, ["intake", "--dataset-dir", str(tmp_path)])

    assert result.exit_code == 2
    assert "no sample" in result.output
