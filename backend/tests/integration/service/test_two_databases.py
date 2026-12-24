"""Neither side can connect to the database of the other (FR-SVC-05)."""

import psycopg
import pytest
from service_support import Databases

from helpdesk.core.config import DatabaseSide


@pytest.mark.parametrize(
    ("side", "role", "other"),
    [
        (DatabaseSide.CORE, "app", DatabaseSide.AGENT),
        (DatabaseSide.CORE, "owner", DatabaseSide.AGENT),
        (DatabaseSide.AGENT, "app", DatabaseSide.CORE),
        (DatabaseSide.AGENT, "owner", DatabaseSide.CORE),
    ],
)
def test_a_role_cannot_connect_to_the_database_of_the_other_side(
    two_databases: Databases, side, role, other
):
    settings = two_databases.settings
    url = settings.db_url(role, settings.database_name(other), side=side)

    def connect() -> None:
        psycopg.connect(
            host=url.host,
            port=url.port,
            dbname=url.database,
            user=url.username,
            password=url.password,
        ).close()

    with pytest.raises(psycopg.OperationalError, match="permission denied"):
        connect()
