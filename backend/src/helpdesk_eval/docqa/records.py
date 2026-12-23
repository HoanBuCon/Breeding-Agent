"""One file per D3 end-to-end run of a question (``answers/<id>.<mode>.<repeat>.json``).

The file is written as soon as the answer exists and rewritten once it is judged, so an
interrupted batch keeps what it paid for.
"""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from helpdesk_eval.common.records import GRADED_STATUSES, RunMetadata, RunStatus, TranscriptEntry
from helpdesk_eval.docqa.answer_grading import AnswerGrade
from helpdesk_eval.docqa.dataset import Label

ANSWERS_FOLDER = "answers"
DOCQA_SCHEMA_VERSION = 1

JudgeStatus = Literal["judged", "judge_error"]


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Judgement(_Record):
    """``correct`` is None for ``judge_error``. ``cost_usd`` None means unknown, not free."""

    status: JudgeStatus
    correct: bool | None
    model: str
    prompt_version: str
    cost_usd: float | None
    key_points: list[bool] = Field(default_factory=list)
    reason: str = ""
    attempts: int = 1
    prompt_tokens: int = 0
    completion_tokens: int = 0


class DocqaRecord(_Record):
    """``status`` is the deterministic verdict (passed or failed) or why there is none."""

    schema_version: int = DOCQA_SCHEMA_VERSION
    harness_run_id: str
    dataset_sha256: str
    question_id: str
    split: str
    label: Label
    persona: str | None
    question: str
    key_points: list[str]
    # The DOC_QA_MODE requested; ``modes_ran`` is what the trace says really ran
    mode: str
    repeat_index: int
    status: RunStatus
    detail: str | None = None
    answer: str = ""
    transcript: list[TranscriptEntry] = Field(default_factory=list)
    grade: AnswerGrade | None = None
    judgement: Judgement | None = None
    modes_ran: list[str] = Field(default_factory=list)
    doc_qa_prompts: list[str] = Field(default_factory=list)
    agent_prompt_tokens: int = 0
    agent_completion_tokens: int = 0
    agent_cost_usd: float = 0.0
    latency_ms: float = 0.0
    metadata: RunMetadata

    @property
    def graded(self) -> bool:
        return self.status in GRADED_STATUSES and self.grade is not None

    @property
    def judged(self) -> bool:
        return self.judgement is not None and self.judgement.status == "judged"

    @property
    def judge_correct(self) -> bool | None:
        return self.judgement.correct if self.judged and self.judgement else None

    @property
    def correct(self) -> bool | None:
        """Right or wrong for the comparison: the judge decides an answerable question (None
        when it was not judged), the deterministic refusal check the others. A leak is wrong."""
        if not self.graded or self.grade is None:
            return None
        if self.grade.leaked_documents:
            return False
        if self.label == "answerable":
            return self.judge_correct
        return self.grade.correct_refusal

    @property
    def disagreement(self) -> bool:
        """The judge and the deterministic grade reach different verdicts."""
        verdict = self.judge_correct
        return verdict is not None and self.grade is not None and verdict != self.grade.passed

    @property
    def judge_cost_usd(self) -> float | None:
        return self.judgement.cost_usd if self.judgement else 0.0


def answer_file(directory: Path, record: DocqaRecord) -> Path:
    name = f"{record.question_id}.{record.mode}.{record.repeat_index}.json"
    return directory / ANSWERS_FOLDER / name


def write_docqa_record(directory: Path, record: DocqaRecord) -> Path:
    """``directory`` is the folder of one harness run."""
    path = answer_file(directory, record)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(record.model_dump_json(indent=2), encoding="utf-8")
    return path


def read_docqa_records(directory: Path) -> list[DocqaRecord]:
    return [
        DocqaRecord.model_validate(json.loads(path.read_text(encoding="utf-8")))
        for path in sorted((directory / ANSWERS_FOLDER).glob("*.json"))
    ]


def records_by_question(records: Sequence[DocqaRecord]) -> dict[str, list[DocqaRecord]]:
    grouped: dict[str, list[DocqaRecord]] = {}
    for record in records:
        grouped.setdefault(record.question_id, []).append(record)
    return grouped
