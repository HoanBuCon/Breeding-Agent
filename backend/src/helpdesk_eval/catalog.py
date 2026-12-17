"""Finding the scenarios to run: by id, service, tag and split."""

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from helpdesk_eval.scenario import Scenario, load_scenario
from helpdesk_eval.test_lock import normalize

DEV_SPLIT = "dev"
TEST_SPLIT = "test"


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
    for ``dev`` never reads a file of the test split."""
    if TEST_SPLIT in selection.splits and not allow_test_split:
        raise FrozenSplitError("the test split needs the explicit allow-test-split flag")
    loaded = []
    for split in selection.splits:
        for path in sorted((root / split).glob("*.yaml")):
            scenario = load_scenario(path)
            if scenario.id != path.stem or scenario.split != split:
                raise ValueError(f"{path}: id and split must match the file name and folder")
            if selection.accepts(scenario):
                loaded.append(
                    LoadedScenario(
                        scenario, path, hashlib.sha256(normalize(path.read_bytes())).hexdigest()
                    )
                )
    return sorted(loaded, key=lambda item: item.scenario.id)
