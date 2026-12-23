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


def test_an_item_is_found_by_its_name_without_diacritics(world, session):
    assert codes(session, "man hinh") == ["HW-MON-24", "HW-MON-27"]


def test_an_item_is_found_by_another_name(world, session):
    assert codes(session, "photoshop") == ["SW-PAID"]
    assert codes(session, "giải nén") == ["SW-FREE"]


def test_an_item_is_found_by_its_code_which_comes_first(world, session):
    assert codes(session, "sw-free")[0] == "SW-FREE"


def test_a_typo_still_finds_the_item(world, session):
    assert codes(session, "photoshp") == ["SW-PAID"]


def test_the_kind_narrows_the_search(world, session):
    assert codes(session, "tai nghe", CatalogKind.SOFTWARE) == []
    assert codes(session, "tai nghe", CatalogKind.HARDWARE) == ["HW-HEADSET", "HW-HEADSET-2"]


def test_a_result_carries_the_policy_and_its_note(world, session):
    (row,) = catalog.search_catalog(session, "torrent")
    assert (row["code"], row["policy"], row["kind"]) == ("SW-BANNED", "banned", "software")
    assert row["policy_note"] == "Ghi chú của SW-BANNED."


def test_a_result_carries_the_classification_its_ticket_would_get(world, session):
    row = catalog.search_catalog(session, "sw-paid-2")[0]
    assert (row["category"], row["subcategory"]) == ("software", "license")


def test_an_item_that_is_not_in_the_catalog_gives_an_empty_list(world, session):
    assert catalog.search_catalog(session, "phan mem khong ton tai") == []


@pytest.mark.parametrize("query", ["", "   ", "!!!"])
def test_a_blank_query_is_refused(world, session, query):
    with pytest.raises(DomainError) as error:
        catalog.search_catalog(session, query)
    assert error.value.code == "invalid_query"
