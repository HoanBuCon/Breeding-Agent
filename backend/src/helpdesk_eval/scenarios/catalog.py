"""Finding the scenarios to run: by id, service, tag, split and suite (Core or Ext)."""

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from helpdesk_eval.common.split_lock import LockError, normalize, require_locked
from helpdesk_eval.scenarios.scenario import Scenario, load_scenario

DEV_SPLIT = "dev"
TEST_SPLIT = "test"
CORE_SUITE = "core"
EXT_SUITE = "ext"
SUITES = (CORE_SUITE, EXT_SUITE)
EXT_TEST_LOCK_NAME = "d1-scenarios-ext-test"


class FrozenSplitError(RuntimeError):
    """The test split may only be run once, after the configuration is frozen (section 6)."""


@dataclass(frozen=True, slots=True)
class LoadedScenario:
    scenario: Scenario
    path: Path
    # Of the file bytes with LF line endings (as in test_lock), so the value can be compared
    # with the hash recorded for the test split
    sha256: str


@dataclass(frozen=True, slots=True)
class ScenarioFilter:
    """Each field narrows the selection; within a field any listed value matches. An empty
    field does not restrict."""

    ids: frozenset[str] = field(default_factory=frozenset)
    services: frozenset[str] = field(default_factory=frozenset)
    tags: frozenset[str] = field(default_factory=frozenset)
    splits: tuple[str, ...] = (DEV_SPLIT,)
    # One suite per run, so that Core and Ext never share a report
    suite: str = CORE_SUITE

    def accepts(self, scenario: Scenario) -> bool:
        return (
            (not self.ids or scenario.id in self.ids)
            and (not self.services or scenario.service in self.services)
            and (not self.tags or bool(self.tags.intersection(scenario.tags)))
        )


def load_scenarios(
    root: Path, selection: ScenarioFilter, *, allow_test_split: bool = False
) -> list[LoadedScenario]:
    """Scenarios in id order. Only the folders of the requested splits are opened, so asking
    for ``dev`` never reads a file of the test split. ``root`` is ``<repository>/eval/scenarios``.

    Raises FrozenSplitError for the test split without ``allow_test_split``, and for the Ext
    test split unless it matches its lock."""
    if TEST_SPLIT in selection.splits and not allow_test_split:
        raise FrozenSplitError("the test split needs the explicit allow-test-split flag")
    if TEST_SPLIT in selection.splits and selection.suite == EXT_SUITE:
        _require_locked_ext(root)
    loaded = []
    for split in selection.splits:
        folder = root / split if selection.suite == CORE_SUITE else root / split / selection.suite
        for path in sorted(folder.glob("*.yaml")):
            scenario = load_scenario(path)
            placed = (path.stem, split, selection.suite)
            if (scenario.id, scenario.split, scenario.suite) != placed:
                raise ValueError(f"{path}: id, split and suite must match the file name and folder")
            if selection.accepts(scenario):
                loaded.append(
                    LoadedScenario(
                        scenario, path, hashlib.sha256(normalize(path.read_bytes())).hexdigest()
                    )
                )
    return sorted(loaded, key=lambda item: item.scenario.id)


def _require_locked_ext(root: Path) -> None:
    lock_path = root.parent / "TEST_LOCK.json"
    try:
        require_locked(lock_path, root.parent.parent, EXT_TEST_LOCK_NAME)
    except LockError as error:
        raise FrozenSplitError(f"the Ext test split cannot be run: {error}") from error
