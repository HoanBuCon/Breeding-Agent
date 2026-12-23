"""``helpdesk-eval compare`` and ``report`` on result folders written the way the harness
writes them."""

from pathlib import Path

from eval_records import intake_record, retrieval_report, scenario_runs
from typer.testing import CliRunner

from helpdesk_eval.cli import app
from helpdesk_eval.docqa.retrieval import write_report
from helpdesk_eval.intake.results import write_intake_record
from helpdesk_eval.scenarios.results import write_record

RIGHT = {"branch": True, "service": True}


def write_scenarios(root: Path, run_id: str, outcomes: dict[str, str], config: str = "A1") -> Path:
    for scenario, letters in outcomes.items():
        for record in scenario_runs(scenario, letters, run_id=run_id, config=config):
            write_record(root, record)
    return root / run_id


def run_compare(*arguments: str):
    return CliRunner().invoke(app, ["compare", *arguments])


def test_two_scenario_folders_are_compared(tmp_path: Path) -> None:
    folder_a = write_scenarios(tmp_path, "run-a", {f"S{n}": "ff" for n in range(10)})
    folder_b = write_scenarios(tmp_path, "run-b", {f"S{n}": "pp" for n in range(10)})

    result = run_compare(str(folder_a), str(folder_b))

    assert result.exit_code == 0
    assert "Scenario comparison (D1)" in result.output
    assert "A1 of run-b cao hơn" in result.output


def test_two_configurations_in_one_folder_are_chosen_by_name(tmp_path: Path) -> None:
    folder = write_scenarios(tmp_path, "run-a", {f"S{n}": "pp" for n in range(4)}, config="A1")
    write_scenarios(tmp_path, "run-a", {f"S{n}": "pf" for n in range(4)}, config="A0")

    ambiguous = run_compare(str(folder), str(folder))
    chosen = run_compare(str(folder), str(folder), "--config-a", "A0", "--config-b", "A1")

    assert ambiguous.exit_code == 2
    assert "['A0', 'A1']" in ambiguous.output
    assert chosen.exit_code == 0
    assert "A = A0 of run-a; B = A1 of run-a" in chosen.output


def test_the_output_is_the_same_for_the_same_seed_and_written_on_request(tmp_path: Path) -> None:
    folder_a = write_scenarios(tmp_path, "run-a", {f"S{n}": "pf" for n in range(6)})
    folder_b = write_scenarios(tmp_path, "run-b", {f"S{n}": "pp" for n in range(6)})
    target = tmp_path / "comparison.md"

    first = run_compare(str(folder_a), str(folder_b), "--output", str(target))
    second = run_compare(str(folder_a), str(folder_b))

    assert first.output == second.output
    assert target.read_text(encoding="utf-8") + "\n" == first.output


def test_two_intake_folders_are_compared(tmp_path: Path) -> None:
    for run_id, correct in (("intake-a", False), ("intake-b", True)):
        for number in range(12):
            write_intake_record(
                tmp_path, intake_record(f"I{number}", {"service": correct}, run_id=run_id)
            )

    result = run_compare(str(tmp_path / "intake-a"), str(tmp_path / "intake-b"))

    assert result.exit_code == 0
    assert "Intake comparison (D2)" in result.output
    assert "intake-b" in result.output


def test_two_retrieval_reports_are_compared_from_folders_and_from_files(tmp_path: Path) -> None:
    write_report(retrieval_report("bm25", {"Q1": 1, "Q2": None}), tmp_path / "a")
    write_report(retrieval_report("hybrid", {"Q1": 1, "Q2": 2}), tmp_path / "b")

    from_folders = run_compare(str(tmp_path / "a"), str(tmp_path / "b"))
    from_files = run_compare(
        str(tmp_path / "a" / "d3-retrieval-dev-bm25.json"),
        str(tmp_path / "b" / "d3-retrieval-dev-hybrid.json"),
    )

    assert from_folders.exit_code == 0
    assert from_folders.output == from_files.output
    assert "Retrieval comparison (D3, dev)" in from_folders.output


def test_runs_of_different_kinds_are_refused(tmp_path: Path) -> None:
    folder = write_scenarios(tmp_path, "run-a", {"S1": "pp"})
    write_report(retrieval_report("bm25", {"Q1": 1}), tmp_path / "d3")

    result = run_compare(str(folder), str(tmp_path / "d3"))

    assert result.exit_code == 2
    assert "not compared" in result.output


def test_runs_that_cannot_be_paired_exit_with_the_reason(tmp_path: Path) -> None:
    folder_a = write_scenarios(tmp_path, "run-a", {"S1": "pp"})
    folder_b = write_scenarios(tmp_path, "run-b", {"S2": "pp"})

    result = run_compare(str(folder_a), str(folder_b))

    assert result.exit_code == 2
    assert "nothing to pair" in result.output


def test_an_empty_folder_is_refused(tmp_path: Path) -> None:
    result = run_compare(str(tmp_path), str(tmp_path))

    assert result.exit_code == 2
    assert "no result files" in result.output


def test_the_report_command_shows_intervals_next_to_the_rates(tmp_path: Path) -> None:
    folder = write_scenarios(tmp_path, "run-a", {f"S{n}": "pf" for n in range(5)})

    result = CliRunner().invoke(app, ["report", str(folder)])

    text = (folder / "report.md").read_text(encoding="utf-8")
    assert result.exit_code == 0
    assert "50.0% [" in text
    assert "percentile bootstrap" in text
