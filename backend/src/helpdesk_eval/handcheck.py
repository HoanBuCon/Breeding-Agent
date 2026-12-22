"""The human check of the judge (EVALUATION_PLAN 2.4): an exported CSV with an empty verdict
column, and the judge-human agreement read back from it.

Selected: a seeded random sample of at least ``MIN_FRACTION`` of the judged runs, every run that
failed, was judged wrong or could not be judged, and every run where judge and deterministic
grade disagree. Only the random sample estimates agreement without bias.
"""

import csv
import io
import math
import random
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from helpdesk_eval.docqa_records import DocqaRecord

MIN_FRACTION = 0.2
# Excel reads UTF-8 correctly only with a byte order mark
ENCODING = "utf-8-sig"
HUMAN_COLUMN = "human_verdict"
RANDOM_REASON = "random"
CORRECT_WORDS = frozenset({"đúng", "dung", "correct", "1", "true"})
WRONG_WORDS = frozenset({"sai", "wrong", "incorrect", "0", "false"})
# A cell starting with one of these is run as a formula by spreadsheet programs
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")
COLUMNS: tuple[str, ...] = (
    "question_id",
    "mode",
    "repeat_index",
    "label",
    "selected_because",
    "in_random_sample",
    "question",
    "key_points",
    "answer",
    "cited",
    "deterministic_passed",
    "judge_correct",
    "judge_reason",
    HUMAN_COLUMN,
)


@dataclass(frozen=True, slots=True)
class Selected:
    record: DocqaRecord
    reasons: tuple[str, ...]

    @property
    def in_random_sample(self) -> bool:
        return RANDOM_REASON in self.reasons


def _key(record: DocqaRecord) -> tuple[str, str, int]:
    return record.question_id, record.mode, record.repeat_index


def select(records: Sequence[DocqaRecord], fraction: float, seed: int) -> list[Selected]:
    if fraction < MIN_FRACTION:
        raise ValueError(f"the random sample must be at least {MIN_FRACTION:.0%}")
    graded = sorted((r for r in records if r.graded), key=_key)
    judged = [r for r in graded if r.judged]
    generator = random.Random(seed)  # noqa: S311 - sampling, not security
    sampled = {_key(r) for r in generator.sample(judged, math.ceil(len(judged) * fraction))}
    selected = []
    for record in graded:
        reasons = [RANDOM_REASON] if _key(record) in sampled else []
        if record.status == "failed" or record.judge_correct is False:
            reasons.append("failed")
        if record.judgement is not None and not record.judged:
            reasons.append("judge_error")
        if record.disagreement:
            reasons.append("disagreement")
        if reasons:
            selected.append(Selected(record, tuple(reasons)))
    return selected


def write_handcheck(records: Sequence[DocqaRecord], path: Path, fraction: float, seed: int) -> int:
    """Raises ``FileExistsError`` rather than overwrite verdicts somebody typed in."""
    selected = select(records, fraction, seed)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    for item in selected:
        writer.writerow({name: _safe(value) for name, value in _row(item).items()})
    with path.open("x", encoding=ENCODING, newline="") as handle:
        handle.write(buffer.getvalue())
    return len(selected)


def _row(item: Selected) -> dict[str, object]:
    r = item.record
    return {
        "question_id": r.question_id,
        "mode": r.mode,
        "repeat_index": r.repeat_index,
        "label": r.label,
        "selected_because": ";".join(item.reasons),
        "in_random_sample": int(item.in_random_sample),
        "question": r.question,
        "key_points": " | ".join(r.key_points),
        "answer": r.answer,
        "cited": ";".join(r.grade.cited) if r.grade else "",
        "deterministic_passed": int(r.grade.passed) if r.grade else "",
        "judge_correct": "" if r.judge_correct is None else int(r.judge_correct),
        "judge_reason": r.judgement.reason if r.judgement else "",
        HUMAN_COLUMN: "",
    }


def _safe(value: object) -> object:
    if isinstance(value, str) and value.startswith(FORMULA_STARTS):
        return f"'{value}"
    return value


@dataclass(frozen=True, slots=True)
class Agreement:
    rows: int
    unfilled: int
    # (agreeing, compared) over the random sample and over every filled row with a judge verdict
    random_sample: tuple[int, int]
    every_row: tuple[int, int]
    disagreeing: tuple[str, ...]


def read_agreement(path: Path) -> Agreement:
    """Raises ``ValueError`` on a verdict that is neither right nor wrong."""
    text = path.read_text(encoding=ENCODING)
    header = text.split("\n", 1)[0]
    # A spreadsheet in a Vietnamese locale saves with semicolons
    delimiter = ";" if header.count(";") > header.count(",") else ","
    rows = list(csv.DictReader(io.StringIO(text), delimiter=delimiter))
    sample: list[bool] = []
    every: list[bool] = []
    disagreeing = []
    unfilled = 0
    for row in rows:
        human = _verdict(row[HUMAN_COLUMN], row["question_id"])
        if human is None:
            unfilled += 1
            continue
        if row["judge_correct"] == "":
            continue
        agrees = human == (row["judge_correct"] == "1")
        every.append(agrees)
        if row["in_random_sample"] == "1":
            sample.append(agrees)
        if not agrees:
            disagreeing.append(f"{row['question_id']} {row['mode']} #{row['repeat_index']}")
    return Agreement(
        len(rows),
        unfilled,
        (sum(sample), len(sample)),
        (sum(every), len(every)),
        tuple(disagreeing),
    )


def _verdict(cell: str, question_id: str) -> bool | None:
    word = cell.strip().casefold()
    if not word:
        return None
    if word in CORRECT_WORDS:
        return True
    if word in WRONG_WORDS:
        return False
    raise ValueError(f"{question_id}: unreadable human verdict {cell!r}; write đúng or sai")


def describe_agreement(agreement: Agreement) -> str:
    def share(part: tuple[int, int]) -> str:
        agreeing, compared = part
        return f"{agreeing / compared:.1%} ({agreeing}/{compared})" if compared else "n/a"

    lines = [
        f"Rows: {agreement.rows}; without a human verdict: {agreement.unfilled}.",
        f"Judge-human agreement on the random sample: {share(agreement.random_sample)}",
        f"Judge-human agreement on all filled rows: {share(agreement.every_row)}",
    ]
    if agreement.disagreeing:
        lines.append("Disagreements: " + ", ".join(agreement.disagreeing))
    return "\n".join(lines)
