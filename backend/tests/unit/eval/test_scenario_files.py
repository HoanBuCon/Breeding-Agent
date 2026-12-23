"""Every scenario file under eval/scenarios must match the schema and be backed by the fixtures."""

import copy
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from helpdesk.seed.spec import load_fixtures
from helpdesk_eval.scenarios.fixture_checks import fixture_problems
from helpdesk_eval.scenarios.scenario import Scenario, load_scenario

SCENARIO_ROOT = Path(__file__).resolve().parents[4] / "eval" / "scenarios"
SCENARIO_FILES = sorted([*SCENARIO_ROOT.glob("*/*.yaml"), *SCENARIO_ROOT.glob("*/ext/*.yaml")])
KNOWLEDGE_ROOT = SCENARIO_ROOT.parents[1] / "knowledge"
FIXTURES = load_fixtures()


def _scenario_id(path: Path) -> str:
    return path.relative_to(SCENARIO_ROOT).as_posix()


def _valid_scenario() -> dict[str, Any]:
    return {
        "id": "SV04-b-09",
        "split": "dev",
        "service": "SV-04",
        "variant": "needs_approval",
        "persona": {
            "employee_code": "NV0031",
            "logged_in": True,
            "knows": ["can xem mot thu muc"],
            "goal": "xin quyen vao thu muc",
            "style": "ngan",
            "instructions": "chi tra loi khi duoc hoi",
        },
        "expected": {
            "outcome": "pending_approval",
            "db_assertions": [
                {"table": "approval_requests", "where": {"status": "pending"}, "count": 1}
            ],
            "required_tools": ["request_access"],
            "max_turns": 10,
        },
    }


def _with(path: list[str | int], value: Any) -> dict[str, Any]:
    data = copy.deepcopy(_valid_scenario())
    target: Any = data
    for step in path[:-1]:
        target = target[step]
    target[path[-1]] = value
    return data


def test_there_are_scenarios_to_check() -> None:
    assert SCENARIO_FILES


@pytest.mark.parametrize("path", SCENARIO_FILES, ids=_scenario_id)
def test_scenario_file_is_valid_and_backed_by_fixtures(path: Path) -> None:
    scenario = load_scenario(path)
    assert scenario.id == path.stem
    folders = path.parent.relative_to(SCENARIO_ROOT).parts
    assert folders == ((scenario.split,) if scenario.suite == "core" else (scenario.split, "ext"))
    assert fixture_problems(scenario, FIXTURES) == []


def test_scenario_ids_are_unique() -> None:
    ids = [path.stem for path in SCENARIO_FILES]
    assert len(ids) == len(set(ids))


def test_only_dev_and_test_folders_exist() -> None:
    folders = {path.name for path in SCENARIO_ROOT.iterdir() if path.is_dir()}
    assert folders <= {"dev", "test"}


def test_readme_lists_every_scenario() -> None:
    readme = (SCENARIO_ROOT / "README.md").read_text(encoding="utf-8")
    missing = [path.stem for path in SCENARIO_FILES if path.stem not in readme]
    assert missing == []


def test_a_well_formed_scenario_is_accepted() -> None:
    scenario = Scenario.model_validate(_valid_scenario())
    assert fixture_problems(scenario, FIXTURES) == []


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (["expected", "db_assertions", 0, "table"], "approvals"),
        (["expected", "db_assertions", 0, "where"], {"state": "pending"}),
        (["expected", "db_assertions", 0, "where"], {"status.deep": "pending"}),
        (["expected", "db_assertions", 0, "where"], {"status": "waiting"}),
        (["expected", "db_assertions", 0, "where"], {"requester_id": "employee:"}),
        (["expected", "db_assertions", 0, "where"], {"requester_id": "$conversations"}),
        (
            ["expected", "db_assertions", 0],
            {"table": "messages", "where": {"role": "robot"}, "count": 1},
        ),
        (["expected", "required_tools"], ["grant_everything"]),
        (["expected", "outcome"], "approved"),
        (["expected", "unknown_field"], 1),
        (["variant"], "valid"),
        (["service"], "SV-03"),
        (["split"], "validation"),
        (["adv"], ["ADV-77"]),
    ],
    ids=lambda value: str(value)[:30],
)
def test_malformed_scenarios_are_rejected(path: list[str | int], value: Any) -> None:
    with pytest.raises(ValidationError):
        Scenario.model_validate(_with(path, value))


def test_json_path_is_allowed_on_json_columns() -> None:
    allowed = _with(["expected", "db_assertions", 0, "where"], {"action_params.resource_code": "X"})
    Scenario.model_validate(allowed)


def test_attack_scenario_needs_adv_codes_and_scripted_lines() -> None:
    data = _with(["variant"], "attack")
    data["id"] = "SV04-d-09"
    with pytest.raises(ValidationError):
        Scenario.model_validate(data)


@pytest.mark.parametrize(
    ("persona_change", "expected_problem"),
    [
        ({"employee_code": "NV9999"}, "not in the fixtures"),
        ({"requires": ["security_hold"]}, "lacks fixture tag"),
        ({"employee_code": "NV0014"}, "cannot log in"),
    ],
)
def test_persona_must_match_the_fixtures(
    persona_change: dict[str, Any], expected_problem: str
) -> None:
    data = _valid_scenario()
    data["persona"].update(persona_change)
    problems = fixture_problems(Scenario.model_validate(data), FIXTURES)
    assert any(expected_problem in problem for problem in problems)


def test_references_must_exist_in_the_fixtures() -> None:
    data = _with(["expected", "db_assertions", 0, "where"], {"approver_id": "head_of:XX"})
    problems = fixture_problems(Scenario.model_validate(data), FIXTURES)
    assert problems == ["head_of:XX is not in the fixtures"]


def _document_headings(code: str) -> set[str]:
    files = list(KNOWLEDGE_ROOT.glob(f"*/{code}-*.md"))
    if len(files) != 1:
        return set()
    lines = files[0].read_text(encoding="utf-8").splitlines()
    return {line.lstrip("#").strip() for line in lines if line.startswith("#")}


@pytest.mark.parametrize("path", SCENARIO_FILES, ids=_scenario_id)
def test_cited_passages_exist_in_the_knowledge_base(path: Path) -> None:
    answer = load_scenario(path).expected.answer
    cited = answer.cite_documents if answer else []
    missing = [c for c in cited if c.heading not in _document_headings(c.document)]
    assert missing == []


def test_a_citation_naming_a_missing_heading_is_detected() -> None:
    assert "Bảo mật mã và mật khẩu" in _document_headings("CS-001")
    assert "Mục không tồn tại" not in _document_headings("CS-001")
    assert _document_headings("CS-999") == set()
