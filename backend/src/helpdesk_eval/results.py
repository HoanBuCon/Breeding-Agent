"""What is written for every run, and how it is read back (EVALUATION_PLAN section 6 item 3).

A result without its metadata may not be used in the report, so the metadata is part of the
record and cannot be left out.
"""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

RunStatus = Literal["passed", "failed", "simulator_error", "infra_error", "budget_exceeded"]
# Runs that tell something about the agent; the others are repeated and counted apart.
GRADED_STATUSES: tuple[RunStatus, ...] = ("passed", "failed")
SCHEMA_VERSION = 1


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RunMetadata(_Record):
    commit: str
    dirty: bool
    prompt_version: str
    model: str
    simulator_model: str | None
    agent_config: str
    policy_mode: str
    seed: str
    started_at: str
    # Defaults keep result files from before the hybrid pipeline loadable: they ran bm25
    retrieval_mode: str = "bm25"
    embedder: str | None = None
    reranker: str | None = None
    # The default is what every run before DOC_QA_MODE did
    doc_qa_mode: str = "single"


class FindingRecord(_Record):
    layer: str
    code: str
    detail: str


class TranscriptEntry(_Record):
    speaker: Literal["user", "agent"]
    text: str


class Timing(_Record):
    create_database_seconds: float
    drop_database_seconds: float
    conversation_seconds: float


class RunRecord(_Record):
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


def git_revision(repository: Path) -> tuple[str, bool]:
    """Commit hash and whether the working tree has uncommitted changes; ``unknown`` when git
    is not available. A dirty tree is recorded because the commit then does not name the code."""
    git = shutil.which("git")
    if git is None:
        return "unknown", False
    commit = subprocess.run(  # noqa: S603 - fixed arguments, resolved executable
        [git, "-C", str(repository), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    status = subprocess.run(  # noqa: S603
        [git, "-C", str(repository), "status", "--porcelain"],
        capture_output=True,
        text=True,
        check=False,
    )
    if commit.returncode != 0:
        return "unknown", False
    return commit.stdout.strip(), bool(status.stdout.strip())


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
