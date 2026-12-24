import pytest
from catalog_rows import build_catalog_world

from helpdesk.core.errors import DomainError
from helpdesk.models.enums import CatalogKind
from helpdesk.services.requests import catalog


@pytest.fixture
def world(owner_session):
    return build_catalog_world(owner_session)


def codes(session, query, kind=None):
    return [row["code"] for row in catalog.search_catalog(session, query, kind)]


def test_items_are_found_by_name_other_name_code_or_typo(world, session):
    assert codes(session, "man hinh") == ["HW-MON-24", "HW-MON-27"]
    assert codes(session, "giải nén") == ["SW-FREE"]
    assert codes(session, "sw-free")[0] == "SW-FREE"
    assert codes(session, "photoshp") == ["SW-PAID"]
    assert codes(session, "tai nghe", CatalogKind.SOFTWARE) == []
    assert codes(session, "phan mem khong ton tai") == []
    with pytest.raises(DomainError) as error:
        codes(session, "!!!")
    assert error.value.code == "invalid_query"


def test_a_result_carries_the_policy_and_its_note(world, session):
    (row,) = catalog.search_catalog(session, "torrent")
    assert (row["code"], row["policy"], row["kind"]) == ("SW-BANNED", "banned", "software")
    assert row["policy_note"] == "Ghi chú của SW-BANNED."
