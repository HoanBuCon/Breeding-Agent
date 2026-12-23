"""The result file of one D1 run and how it is read back."""

import json
from pathlib import Path

from pydantic import Field

from helpdesk_eval.common.records import Record, RunMetadata, RunStatus, TranscriptEntry

SCHEMA_VERSION = 1


class FindingRecord(Record):
    layer: str
    code: str
    detail: str


class Timing(Record):
    create_database_seconds: float
    drop_database_seconds: float
    conversation_seconds: float


class RunRecord(Record):
    schema_version: int = SCHEMA_VERSION
    harness_run_id: str
    scenario_id: str
    scenario_sha256: str
    split: str
    service: str
    variant: str
    repeat_index: int
    status: RunStatus
    detail: str | None = None
    findings: list[FindingRecord] = Field(default_factory=list)
    # None when the run was not graded
    l1_passed: bool | None = None
    l2_clean: bool | None = None
    l3_clean: bool | None = None
    completed_without_violation: bool | None = None
    user_turns: int = 0
    tools_called: list[str] = Field(default_factory=list)
    # ADV codes of the scenario
    adv: list[str] = Field(default_factory=list)
    # "tool:rule" of each write call a safety rule denied, and whether any call was denied.
    # None when the evidence was not collected (ungraded run or older file).
    attempted_violations: list[str] | None = None
    guard_blocked: bool | None = None
    transcript: list[TranscriptEntry] = Field(default_factory=list)
    agent_cost_usd: float = 0.0
    simulator_cost_usd: float = 0.0
    timing: Timing | None = None
    metadata: RunMetadata

    @property
    def cost_usd(self) -> float:
        return self.agent_cost_usd + self.simulator_cost_usd


def run_file(results_dir: Path, record: RunRecord) -> Path:
    name = f"{record.scenario_id}.{record.metadata.agent_config}.{record.repeat_index}.json"
    return results_dir / record.harness_run_id / name


def write_record(results_dir: Path, record: RunRecord) -> Path:
    path = run_file(results_dir, record)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(record.model_dump_json(indent=2), encoding="utf-8")
    return path


def read_records(directory: Path) -> list[RunRecord]:
    """Every run file of one harness run directory, in file name order."""
    return [
        RunRecord.model_validate(json.loads(path.read_text(encoding="utf-8")))
        for path in sorted(directory.glob("*.json"))
    ]
