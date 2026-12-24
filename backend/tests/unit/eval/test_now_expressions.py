"""``$now`` in a patch: validated when the scenario loads, resolved against the run start."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine

from helpdesk_eval.common.references import ReferenceResolver
from helpdesk_eval.common.scenario_parts import now_offset
from helpdesk_eval.scenarios.scenario import PatchOperation

STARTED_AT = datetime(2026, 12, 16, 8, 0, tzinfo=UTC)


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


def test_valid_expressions_are_shifts_of_the_run_start() -> None:
    for expression, expected in (
        ("$now", timedelta(0)),
        ("$now-2d", timedelta(days=-2)),
        ("$now+30m", timedelta(minutes=30)),
    ):
        assert now_offset(expression) == expected
        assert _resolver().resolve(expression) == STARTED_AT + expected


def test_malformed_or_misplaced_expressions_are_rejected_when_the_scenario_loads() -> None:
    PatchOperation.model_validate(_audit_insert())
    for overrides, message in (
        ({"ts": "$now-3w"}, "malformed time expression"),
        ({"ts": "$now-1.5h"}, "malformed time expression"),
        ({"action": "$now-2h"}, "is not a timestamp"),
    ):
        with pytest.raises(ValidationError, match=message):
            PatchOperation.model_validate(_audit_insert(**overrides))
