from collections.abc import Iterator

import pytest
from seed_helpers import NOW, truncate
from sqlalchemy import Engine

from helpdesk.core.clock import FrozenClock
from helpdesk.core.config import Settings
from helpdesk.seed import populate


@pytest.fixture(scope="module")
def secret(settings: Settings) -> str:
    return settings.app_secret_key.get_secret_value()


@pytest.fixture(scope="module")
def seeded(owner_engine: Engine, secret: str) -> Iterator[Engine]:
    """Test database seeded once per module; emptied again for the other tests."""
    truncate(owner_engine)
    populate(owner_engine, clock=FrozenClock(NOW), secret=secret)
    yield owner_engine
    truncate(owner_engine)
