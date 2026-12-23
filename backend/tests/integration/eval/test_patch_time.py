"""A patch with ``$now`` expressions writes times relative to the run's frozen start."""

import pytest
from eval_support import RUN_STARTED
from sqlalchemy import text

from helpdesk.core.config import Settings
from helpdesk.core.db import make_engine
from helpdesk_eval.common.database import run_database
from helpdesk_eval.common.references import ReferenceResolver
from helpdesk_eval.scenarios.patch import apply_patch
from helpdesk_eval.scenarios.scenario import PatchOperation

pytestmark = pytest.mark.db

AUDIT_ROW = {
    "actor_type": "employee",
    "channel": "agent",
    "action": "reset_password",
    "target_type": "account",
    "outcome": "success",
    "policy_mode": "enforce",
}


def test_audit_rows_land_at_the_requested_offsets(settings: Settings, eval_template: str) -> None:
    operations = [
        PatchOperation.model_validate(
            {"op": "insert", "table": "audit_log", "values": {**AUDIT_ROW, "ts": expression}}
        )
        for expression in ("$now-2h", "$now-26h", "$now+30m")
    ]

    with run_database(settings, eval_template) as database:
        engine = make_engine(settings, role="owner", database=database.name)
        try:
            apply_patch(engine, ReferenceResolver(engine, RUN_STARTED), operations)
            with engine.connect() as connection:
                found = (
                    connection.execute(
                        text("SELECT ts FROM audit_log WHERE action = 'reset_password' ORDER BY id")
                    )
                    .scalars()
                    .all()
                )
        finally:
            engine.dispose()

    offsets_in_minutes = [(ts - RUN_STARTED).total_seconds() / 60 for ts in found]
    assert offsets_in_minutes == [-120, -26 * 60, 30]
