"""The lock on the test splits (EVALUATION_PLAN section 6 item 2 and the datasheet).

``eval/TEST_LOCK.json`` records one SHA-256 per test split. The hash is taken over bytes with
CRLF turned into LF (the repository has both, and CI runs on Linux), and over the relative
POSIX path as well as the content for a directory, in sorted path order. A split that is not
locked yet says so and why. The only way to replace a hash is :func:`relock`, which needs a
reason and keeps the old record in ``history``.
"""

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = 1
Kind = Literal["file", "directory"]
Status = Literal["locked", "unlocked"]
State = Literal["match", "mismatch", "unlocked"]


class LockError(ValueError):
    """The lock file cannot be changed as asked."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HistoryEntry(_Strict):
    sha256: str
    count: int
    locked_on: date
    reason: str
    superseded_on: date


class LockedSet(_Strict):
    kind: Kind
    path: str
    status: Status
    # Lines of a file, files of a directory
    count: int | None = None
    sha256: str | None = None
    locked_on: date | None = None
    reason: str | None = None
    history: list[HistoryEntry] = Field(default_factory=list)


class LockFile(_Strict):
    schema_version: int = SCHEMA_VERSION
    sets: dict[str, LockedSet]


@dataclass(frozen=True, slots=True)
class Digest:
    sha256: str
    count: int


@dataclass(frozen=True, slots=True)
class CheckResult:
    name: str
    state: State
    detail: str

    @property
    def failed(self) -> bool:
        return self.state == "mismatch"


def normalize(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def hash_entries(entries: Iterable[tuple[str, bytes]]) -> str:
    """Hash of (relative POSIX path, content) pairs, whatever order they come in."""
    digest = hashlib.sha256()
    for path, content in sorted(entries, key=lambda entry: entry[0]):
        digest.update(path.encode("utf-8") + b"\0" + normalize(content) + b"\0")
    return digest.hexdigest()


def hash_file(path: Path) -> Digest:
    data = normalize(path.read_bytes())
    return Digest(hashlib.sha256(data).hexdigest(), sum(1 for line in data.split(b"\n") if line))


# The scenario catalogue reads only these files (``catalog.py``); anything else in the folder,
# such as Thumbs.db or an editor's backup, is not part of the split and must not break the lock.
SCENARIO_PATTERN = "*.yaml"


def hash_directory(directory: Path) -> Digest:
    entries = [
        (file.relative_to(directory).as_posix(), file.read_bytes())
        for file in directory.glob(SCENARIO_PATTERN)
        if file.is_file()
    ]
    return Digest(hash_entries(entries), len(entries))


def digest_of(entry: LockedSet, root: Path) -> Digest | None:
    """None when the path does not exist."""
    target = root / entry.path
    if entry.kind == "file":
        return hash_file(target) if target.is_file() else None
    return hash_directory(target) if target.is_dir() else None


def load_lock(path: Path) -> LockFile:
    return LockFile.model_validate(json.loads(path.read_text(encoding="utf-8")))


def _save(path: Path, lock: LockFile) -> None:
    text = json.dumps(lock.model_dump(mode="json"), ensure_ascii=False, indent=2)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def check_lock(lock_path: Path, root: Path) -> list[CheckResult]:
    results: list[CheckResult] = []
    for name, entry in load_lock(lock_path).sets.items():
        if entry.status == "unlocked":
            results.append(CheckResult(name, "unlocked", entry.reason or "not locked"))
            continue
        current = digest_of(entry, root)
        if current is None:
            results.append(CheckResult(name, "mismatch", f"{entry.path} is missing"))
        elif current.sha256 != entry.sha256 or current.count != entry.count:
            results.append(
                CheckResult(
                    name,
                    "mismatch",
                    f"{entry.path}: locked {entry.sha256} ({entry.count}), "
                    f"now {current.sha256} ({current.count})",
                )
            )
        else:
            results.append(CheckResult(name, "match", f"{entry.sha256} ({entry.count})"))
    return results


def require_locked(lock_path: Path, root: Path, name: str) -> None:
    """Raises LockError unless the test split ``name`` is locked and still matches its lock."""
    for result in check_lock(lock_path, root):
        if result.name == name:
            if result.state != "match":
                label = "not locked yet" if result.state == "unlocked" else "changed after lock"
                raise LockError(f"{name} is {label} ({result.detail})")
            return
    raise LockError(f"{name} has no entry in {lock_path.name}")


def relock(lock_path: Path, root: Path, name: str, reason: str, today: date) -> LockedSet:
    """Lock ``name`` at its current content. A previous lock goes to ``history``."""
    if not reason.strip():
        raise LockError("a reason is required to lock or relock a test split")
    lock = load_lock(lock_path)
    entry = lock.sets.get(name)
    if entry is None:
        raise LockError(f"unknown test split {name!r}; known: {', '.join(lock.sets)}")
    current = digest_of(entry, root)
    if current is None:
        raise LockError(f"{entry.path} does not exist")
    history = list(entry.history)
    if entry.status == "locked" and entry.sha256 and entry.count is not None and entry.locked_on:
        history.append(
            HistoryEntry(
                sha256=entry.sha256,
                count=entry.count,
                locked_on=entry.locked_on,
                reason=entry.reason or "",
                superseded_on=today,
            )
        )
    updated = entry.model_copy(
        update={
            "status": "locked",
            "count": current.count,
            "sha256": current.sha256,
            "locked_on": today,
            "reason": reason.strip(),
            "history": history,
        }
    )
    lock.sets[name] = updated
    _save(lock_path, lock)
    return updated
