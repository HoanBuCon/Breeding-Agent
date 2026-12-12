from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from seed_helpers import GENERATED_COUNT, LAST_PERSONA, NOW, dump, scalar, truncate
from sqlalchemy import Engine, text

from helpdesk.core.clock import FrozenClock
from helpdesk.seed import SeedError, populate


def _seed_and_dump(engine: Engine, secret: str, **kwargs: Any) -> dict[str, list[tuple[Any, ...]]]:
    truncate(engine)
    populate(engine, clock=FrozenClock(NOW), secret=secret, **kwargs)
    return dump(engine)


def test_double_seeding_is_identical_including_ids_and_hashes(
    owner_engine: Engine, secret: str
) -> None:
    first = _seed_and_dump(owner_engine, secret)
    second = _seed_and_dump(owner_engine, secret)
    truncate(owner_engine)
    assert first == second
    assert len(first["employees"]) == 55


def _employee_rows(engine: Engine) -> list[Any]:
    query = (
        "SELECT code, full_name, department_id, title, role, manager_id, email "
        "FROM employees ORDER BY id"
    )
    with engine.connect() as conn:
        return list(conn.execute(text(query)).all())


def test_a_different_seed_changes_only_generated_people(owner_engine: Engine, secret: str) -> None:
    _seed_and_dump(owner_engine, secret, seed=1)
    first = _employee_rows(owner_engine)
    _seed_and_dump(owner_engine, secret, seed=2)
    second = _employee_rows(owner_engine)
    truncate(owner_engine)

    def split(rows: list[Any]) -> tuple[list[Any], list[Any]]:
        return (
            [r for r in rows if r[0] <= LAST_PERSONA],
            [r for r in rows if r[0] > LAST_PERSONA],
        )

    personas_1, generated_1 = split(first)
    personas_2, generated_2 = split(second)
    assert personas_1 == personas_2
    assert len(generated_1) == GENERATED_COUNT
    assert [r[1] for r in generated_1] != [r[1] for r in generated_2]


def test_refuses_a_database_that_already_has_data(seeded: Engine, secret: str) -> None:
    with pytest.raises(SeedError, match="already has data"):
        populate(seeded, clock=FrozenClock(NOW), secret=secret)
    assert scalar(seeded, "SELECT count(*) FROM employees") == 55


def test_dates_are_relative_to_the_injected_clock(owner_engine: Engine, secret: str) -> None:
    later = datetime(2027, 3, 1, 9, 30, tzinfo=UTC)
    truncate(owner_engine)
    populate(owner_engine, clock=FrozenClock(later), secret=secret)
    try:
        locked_until = scalar(
            owner_engine, "SELECT locked_until FROM accounts WHERE username='vietpq'"
        )
        start_date = scalar(owner_engine, "SELECT start_date FROM employees WHERE code='NV0019'")
        assert locked_until == later + timedelta(minutes=12)
        assert start_date == date(2027, 3, 11)
    finally:
        truncate(owner_engine)
