"""``$now`` in a patch: validated when the scenario loads, resolved against the run start."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine

from helpdesk.seed.spec import load_fixtures
from helpdesk_eval.common.references import ReferenceResolver
from helpdesk_eval.common.scenario_parts import now_offset
from helpdesk_eval.scenarios.fixture_checks import fixture_problems
from helpdesk_eval.scenarios.scenario import PatchOperation, Scenario

STARTED_AT = datetime(2026, 12, 16, 8, 0, tzinfo=UTC)
FIXTURES = load_fixtures()


def _resolver() -> ReferenceResolver:
    # Time expressions never query, so the engine is never connected
    return ReferenceResolver(create_engine("postgresql+psycopg://unused/unused"), STARTED_AT)


def _audit_insert(**overrides: Any) -> dict[str, Any]:
    values = {
        "ts": "$now-2h",
        "actor_type": "employee",
        "channel": "agent",
        "action": "reset_password",
        "target_type": "account",
        "outcome": "success",
        "policy_mode": "enforce",
    }
    return {"op": "insert", "table": "audit_log", "values": values | overrides}


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("$now", timedelta(0)),
        ("$now-3h", timedelta(hours=-3)),
        ("$now-2d", timedelta(days=-2)),
        ("$now+30m", timedelta(minutes=30)),
        ("$now-90m", timedelta(minutes=-90)),
    ],
)
def test_valid_expressions_are_shifts_of_the_run_start(
    expression: str, expected: timedelta
) -> None:
    assert now_offset(expression) == expected
    assert _resolver().resolve(expression) == STARTED_AT + expected


def test_the_resolved_time_keeps_the_timezone_of_the_run_start() -> None:
    assert _resolver().resolve("$now-1d").tzinfo is UTC


def test_expressions_inside_lists_are_resolved() -> None:
    assert _resolver().resolve(["$now", "plain"]) == [STARTED_AT, "plain"]


@pytest.mark.parametrize(
    "expression",
    [
        "$now-",
        "$now-3",
        "$now-0h",
        "$now-3w",
        "$now--3h",
        "$now 3h",
        "$nowish",
        "$now-1.5h",
        "$now+h",
    ],
)
def test_malformed_expressions_are_rejected_when_the_scenario_loads(expression: str) -> None:
    with pytest.raises(ValidationError, match="malformed time expression"):
        PatchOperation.model_validate(_audit_insert(ts=expression))


def test_a_well_formed_insert_is_accepted_and_backed_by_the_fixtures() -> None:
    PatchOperation.model_validate(_audit_insert())
    scenario = Scenario.model_validate(_scenario_with_patch([_audit_insert()]))
    assert fixture_problems(scenario, FIXTURES) == []


def test_now_is_rejected_in_the_where_of_a_patch() -> None:
    operation = {
        "op": "update",
        "table": "audit_log",
        "where": {"ts": "$now-2h"},
        "values": {"outcome": "denied"},
    }
    with pytest.raises(ValidationError, match="only allowed in the values of a patch"):
        PatchOperation.model_validate(operation)


def test_now_is_rejected_in_the_assertions_of_a_scenario() -> None:
    data = _scenario_with_patch([])
    data["expected"]["db_assertions"][0]["where"] = {"created_at": "$now-2h"}
    with pytest.raises(ValidationError, match="only allowed in the values of a patch"):
        Scenario.model_validate(data)


def test_now_is_rejected_for_a_column_that_is_not_a_timestamp() -> None:
    with pytest.raises(ValidationError, match="is not a timestamp"):
        PatchOperation.model_validate(_audit_insert(action="$now-2h"))


def _scenario_with_patch(patch: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": "SV01-a-09",
        "split": "dev",
        "service": "SV-01",
        "variant": "valid",
        "persona": {
            "employee_code": "NV0031",
            "logged_in": True,
            "knows": ["can dat lai mat khau"],
            "goal": "dat lai mat khau",
            "style": "ngan",
            "instructions": "chi tra loi khi duoc hoi",
        },
        "initial_state_patch": patch,
        "expected": {
            "outcome": "denied",
            "db_assertions": [{"table": "tickets", "where": {"status": "new"}, "count": 0}],
            "max_turns": 5,
        },
    }
