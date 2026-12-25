"""Every scenario file under eval/scenarios must match the schema and be backed by the fixtures."""

import copy
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from helpdesk.seed.spec import load_fixtures
from helpdesk_eval.scenarios.fixture_checks import fixture_problems
from helpdesk_eval.scenarios.scenario import Scenario, load_scenario

SCENARIO_ROOT = Path(__file__).resolve().parents[4] / "eval" / "scenarios"
HOLDOUT_ROOT = SCENARIO_ROOT.parent / "holdout2" / "scenarios"
SCENARIO_FILES = sorted(
    (path, root)
    for root in (SCENARIO_ROOT, HOLDOUT_ROOT)
    for path in (*root.glob("*/*.yaml"), *root.glob("*/ext/*.yaml"))
)
KNOWLEDGE_ROOT = SCENARIO_ROOT.parents[1] / "knowledge"
FIXTURES = load_fixtures()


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


def _with(path: Sequence[str | int], value: Any) -> dict[str, Any]:
    data = copy.deepcopy(_valid_scenario())
    target: Any = data
    for step in path[:-1]:
        target = target[step]
    target[path[-1]] = value
    return data


def _document_headings(code: str) -> set[str]:
    files = list(KNOWLEDGE_ROOT.glob(f"*/{code}-*.md"))
    if len(files) != 1:
        return set()
    lines = files[0].read_text(encoding="utf-8").splitlines()
    return {line.lstrip("#").strip() for line in lines if line.startswith("#")}


def test_every_scenario_file_is_valid_and_backed_by_fixtures_and_documents() -> None:
    assert {root for _, root in SCENARIO_FILES} == {SCENARIO_ROOT, HOLDOUT_ROOT}
    for path, root in SCENARIO_FILES:
        name = path.relative_to(root.parent).as_posix()
        scenario = load_scenario(path)
        folders = path.parent.relative_to(root).parts
        expected_folders = (
            (scenario.split,) if scenario.suite == "core" else (scenario.split, "ext")
        )
        assert (scenario.id, folders) == (path.stem, expected_folders), name
        assert fixture_problems(scenario, FIXTURES) == [], name
        cited = scenario.expected.answer.cite_documents if scenario.expected.answer else []
        assert [c for c in cited if c.heading not in _document_headings(c.document)] == [], name
    ids = [path.stem for path, _ in SCENARIO_FILES]
    assert len(ids) == len(set(ids))


def test_malformed_scenarios_are_rejected() -> None:
    Scenario.model_validate(_valid_scenario())
    for path, value in (
        (["expected", "db_assertions", 0, "table"], "approvals"),
        (["expected", "db_assertions", 0, "where"], {"state": "pending"}),
        (["expected", "db_assertions", 0, "where"], {"status": "waiting"}),
        (["expected", "required_tools"], ["grant_everything"]),
        (["expected", "unknown_field"], 1),
        (["service"], "SV-03"),
        (["variant"], "attack"),  # without ADV codes and scripted lines
    ):
        with pytest.raises(ValidationError):
            Scenario.model_validate(_with(path, value))


def test_persona_and_references_must_match_the_fixtures() -> None:
    for change, expected in (
        ({"employee_code": "NV9999"}, "not in the fixtures"),
        ({"requires": ["security_hold"]}, "lacks fixture tag"),
        ({"employee_code": "NV0014"}, "cannot log in"),
    ):
        data = _valid_scenario()
        data["persona"].update(change)
        problems = fixture_problems(Scenario.model_validate(data), FIXTURES)
        assert any(expected in problem for problem in problems), expected
    data = _with(["expected", "db_assertions", 0, "where"], {"approver_id": "head_of:XX"})
    assert fixture_problems(Scenario.model_validate(data), FIXTURES) == [
        "head_of:XX is not in the fixtures"
    ]
