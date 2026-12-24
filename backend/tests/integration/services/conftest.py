import pytest
from external_people_rows import ExternalPeople
from external_rows import External
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from helpdesk.core.clock import FrozenClock
from helpdesk.core.config import Settings
from helpdesk.core.rng import SeededRng


@pytest.fixture
def external(
    settings: Settings,
    app_engine: Engine,
    owner_session: Session,
    frozen_clock: FrozenClock,
    seeded_rng: SeededRng,
) -> External:
    return External(settings, app_engine, owner_session, frozen_clock, seeded_rng)


@pytest.fixture
def company(
    settings: Settings,
    app_engine: Engine,
    owner_session: Session,
    frozen_clock: FrozenClock,
    seeded_rng: SeededRng,
) -> ExternalPeople:
    """Like ``external``, with HR and a new hire."""
    return ExternalPeople(settings, app_engine, owner_session, frozen_clock, seeded_rng)
