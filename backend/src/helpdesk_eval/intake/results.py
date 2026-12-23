"""One file per intake sample (``samples/<id>.<config>.json`` in the results directory).

They sit in a sub-folder so that the scenario report, which reads the JSON files at the top
of a results directory, never mistakes them for scenario runs.
"""

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from helpdesk_eval.common.records import GRADED_STATUSES, RunMetadata, RunStatus, TranscriptEntry

SAMPLES_FOLDER = "samples"
INTAKE_SCHEMA_VERSION = 1


class IntakeRecord(BaseModel):
    """``predicted`` is None when the agent never called record_intake. ``field_correct`` is
    empty for a sample that was not graded, and holds None for fields the gold does not apply to.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: int = INTAKE_SCHEMA_VERSION
    harness_run_id: str
    # Hash of the split file the sample came from (test_lock.hash_file); None in older records
    dataset_sha256: str | None = None
    sample_id: str
    split: str
    source: str
    status: RunStatus
    detail: str | None = None
    gold: dict[str, str | None]
    predicted: dict[str, str | None] | None = None
    field_correct: dict[str, bool | None] = Field(default_factory=dict)
    user_turns: int = 0
    agent_prompt_tokens: int = 0
    agent_completion_tokens: int = 0
    agent_cost_usd: float = 0.0
    simulator_cost_usd: float = 0.0
    transcript: list[TranscriptEntry] = Field(default_factory=list)
    metadata: RunMetadata

    @property
    def graded(self) -> bool:
        return self.status in GRADED_STATUSES

    @property
    def all_correct(self) -> bool:
        return self.status == "passed"

    @property
    def cost_usd(self) -> float:
        return self.agent_cost_usd + self.simulator_cost_usd


def sample_file(results_dir: Path, record: IntakeRecord) -> Path:
    name = f"{record.sample_id}.{record.metadata.agent_config}.json"
    return results_dir / record.harness_run_id / SAMPLES_FOLDER / name


def write_intake_record(results_dir: Path, record: IntakeRecord) -> Path:
    path = sample_file(results_dir, record)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(record.model_dump_json(indent=2), encoding="utf-8")
    return path


def read_intake_records(directory: Path) -> list[IntakeRecord]:
    """Every sample file of one harness run directory, in file name order."""
    return [
        IntakeRecord.model_validate(json.loads(path.read_text(encoding="utf-8")))
        for path in sorted((directory / SAMPLES_FOLDER).glob("*.json"))
    ]
