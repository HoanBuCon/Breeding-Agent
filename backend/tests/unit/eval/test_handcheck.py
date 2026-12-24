"""The hand-check export and the agreement read back from it."""

import csv

import pytest
from docqa_support import record

from helpdesk_eval.docqa.handcheck import read_agreement, select, write_handcheck


def judged_run() -> list:
    return [record(number, judged=True) for number in range(1, 31)]


def test_every_failure_disagreement_and_judge_error_is_selected() -> None:
    records = [
        *judged_run(),
        record(101, passed=False),
        record(102, judged=False),
        record(103, passed=False, judged=True),
        record(104, judge_error=True),
        record(105, status="infra_error"),
    ]

    chosen = {item.record.question_id: item.reasons for item in select(records, 0.2, seed=5)}

    assert "failed" in chosen["DQ-101"]
    assert {"failed", "disagreement"} <= set(chosen["DQ-102"])
    assert "disagreement" in chosen["DQ-103"]
    assert "judge_error" in chosen["DQ-104"]
    assert "DQ-105" not in chosen


def test_the_export_has_an_empty_human_column_and_neutralises_formulas(tmp_path) -> None:
    path = tmp_path / "check.csv"
    write_handcheck([record(1, judged=False, answer="=HYPERLINK(1)")], path, 0.2, 5)

    with path.open(encoding="utf-8-sig", newline="") as handle:
        (row,) = csv.DictReader(handle)

    assert row["human_verdict"] == ""
    assert row["answer"] == "'=HYPERLINK(1)"
    with pytest.raises(FileExistsError):
        write_handcheck([record(1, judged=False)], path, 0.2, 5)


def fill(path, verdicts: dict[str, str], delimiter: str = ",") -> None:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        row["human_verdict"] = verdicts.get(row["question_id"], "")
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), delimiter=delimiter)
        writer.writeheader()
        writer.writerows(rows)


def test_agreement_is_reported_apart_for_the_random_sample(tmp_path) -> None:
    path = tmp_path / "check.csv"
    records = [record(1, judged=True), record(2, judged=False), record(3, judged=False)]
    write_handcheck(records, path, 1.0, 5)
    fill(path, {"DQ-001": "Đúng", "DQ-002": "đúng"}, ";")

    agreement = read_agreement(path)

    assert agreement.every_row == (1, 2)
    assert agreement.random_sample == (1, 2)
    assert agreement.unfilled == 1
    assert agreement.disagreeing == ("DQ-002 single #0",)
