from collections.abc import Iterator

import pytest
from eval_support import TEMPLATE, build_template, drop_database

from helpdesk.core.config import Settings


@pytest.fixture(scope="session")
def eval_template(settings: Settings, test_database: str) -> Iterator[str]:
    build_template(settings)
    yield TEMPLATE
    drop_database(settings, TEMPLATE)
