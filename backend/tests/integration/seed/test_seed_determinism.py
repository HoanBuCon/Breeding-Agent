from typing import Any

import pytest
from seed_helpers import NOW, dump, scalar, truncate
from sqlalchemy import Engine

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


def test_refuses_a_database_that_already_has_data(seeded: Engine, secret: str) -> None:
    with pytest.raises(SeedError, match="already has data"):
        populate(seeded, clock=FrozenClock(NOW), secret=secret)
    assert scalar(seeded, "SELECT count(*) FROM employees") == 55
