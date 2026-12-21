"""Reads two result locations of the same kind and compares them (``helpdesk-eval compare``).

A location is a harness run folder (scenarios or intake) or a D3 retrieval report: either the
JSON file itself or the folder that holds exactly one of them.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from helpdesk_eval.compare_intake import compare_intake
from helpdesk_eval.compare_retrieval import compare_retrieval
from helpdesk_eval.compare_scenarios import compare_scenarios
from helpdesk_eval.comparison import Comparison, ComparisonRefused
from helpdesk_eval.docqa_retrieval import RetrievalReport
from helpdesk_eval.intake_results import SAMPLES_FOLDER, IntakeRecord, read_intake_records
from helpdesk_eval.results import RunMetadata, RunRecord, read_records
from helpdesk_eval.uncertainty import DEFAULT_SETTINGS, BootstrapSettings

Kind = Literal["scenarios", "intake", "retrieval"]
RETRIEVAL_FILE_PATTERN = "d3-retrieval-*.json"


def compare_locations(
    location_a: Path,
    location_b: Path,
    *,
    config_a: str | None = None,
    config_b: str | None = None,
    settings: BootstrapSettings = DEFAULT_SETTINGS,
) -> Comparison:
    """Raises ``ComparisonRefused`` when the locations cannot be paired."""
    kind = _kind_of(location_a)
    if _kind_of(location_b) != kind:
        raise ComparisonRefused(f"{location_a} holds {kind} results but {location_b} does not")
    if kind == "retrieval":
        return compare_retrieval(_read_retrieval(location_a), _read_retrieval(location_b), settings)
    if kind == "intake":
        records_a, label_a = _choose_config(read_intake_records(location_a), config_a, location_a)
        records_b, label_b = _choose_config(read_intake_records(location_b), config_b, location_b)
        return compare_intake(records_a, records_b, label_a, label_b, settings)
    scenario_a, label_a = _choose_config(read_records(location_a), config_a, location_a)
    scenario_b, label_b = _choose_config(read_records(location_b), config_b, location_b)
    return compare_scenarios(scenario_a, scenario_b, label_a, label_b, settings)


def _kind_of(location: Path) -> Kind:
    if location.is_file():
        return "retrieval"
    if (location / SAMPLES_FOLDER).is_dir():
        return "intake"
    if any(location.glob(RETRIEVAL_FILE_PATTERN)):
        return "retrieval"
    if any(location.glob("*.json")):
        return "scenarios"
    raise ComparisonRefused(f"{location} holds no result files")


def _read_retrieval(location: Path) -> RetrievalReport:
    if location.is_dir():
        files = sorted(location.glob(RETRIEVAL_FILE_PATTERN))
        if len(files) != 1:
            raise ComparisonRefused(
                f"{location} holds {len(files)} retrieval reports; name the JSON file to compare"
            )
        location = files[0]
    return RetrievalReport.model_validate_json(location.read_text(encoding="utf-8"))


def _choose_config[Record: (RunRecord, IntakeRecord)](
    records: Sequence[Record], requested: str | None, location: Path
) -> tuple[list[Record], str]:
    """The records of one agent configuration, with the label that names them in the report."""
    configs = sorted({_metadata(record).agent_config for record in records})
    if requested is None and len(configs) == 1:
        requested = configs[0]
    if requested not in configs:
        raise ComparisonRefused(
            f"{location} has configurations {configs}; choose one with the config option"
        )
    chosen = [record for record in records if _metadata(record).agent_config == requested]
    return chosen, f"{requested} of {location.name}"


def _metadata(record: RunRecord | IntakeRecord) -> RunMetadata:
    return record.metadata
