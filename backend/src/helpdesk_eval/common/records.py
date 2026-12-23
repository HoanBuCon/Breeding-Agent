"""What every result file holds, whichever the evaluation set (EVALUATION_PLAN section 6 item 3).

A result without its metadata may not be used in the report, so the metadata is part of the
record and cannot be left out.
"""

import shutil
import subprocess
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

RunStatus = Literal["passed", "failed", "simulator_error", "infra_error", "budget_exceeded"]
# Runs that tell something about the agent; the others are repeated and counted apart.
GRADED_STATUSES: tuple[RunStatus, ...] = ("passed", "failed")


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RunMetadata(Record):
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


class TranscriptEntry(Record):
    speaker: Literal["user", "agent"]
    text: str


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
