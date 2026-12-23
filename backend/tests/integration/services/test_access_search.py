import pytest
from access_rows import add_resource, agent_login_ctx, build_access_world, conversation_for
from sqlalchemy import select

from helpdesk.core.errors import DomainError
from helpdesk.models.access import GroupMembership
from helpdesk.models.org import Account
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.requests import access


@pytest.fixture
def aw(owner_session):
    return build_access_world(owner_session)


def codes(rows):
    return [row["code"] for row in rows]


def test_search_finds_by_code(aw, session):
    assert codes(access.search_resources(session, "KD-HOPDONG")) == ["KD-HOPDONG"]


def test_search_ignores_case_and_diacritics_in_the_name(aw, session):
    assert codes(access.search_resources(session, "TAI NGUYEN kd-hopdong")) == ["KD-HOPDONG"]
    assert codes(access.search_resources(session, "tài nguyên kd-baogia")) == ["KD-BAOGIA"]


def test_search_with_a_shared_word_returns_every_match_in_code_order(aw, session):
    assert codes(access.search_resources(session, "kd")) == ["KD-BAOGIA", "KD-HOPDONG", "KD-REPO"]


def test_search_puts_the_exact_code_first(aw, session):
    aw_codes = codes(access.search_resources(session, "chung"))
    assert aw_codes[0] == "CHUNG"
    assert "KT-CHUNGTU" in aw_codes


def test_search_tolerates_a_typo_when_nothing_matches_exactly(aw, session):
    assert codes(access.search_resources(session, "hopdog")) == ["KD-HOPDONG"]


def test_search_with_no_match_returns_nothing(aw, session):
    assert access.search_resources(session, "zzzzqqqq") == []


def test_search_reports_what_the_agent_needs_to_choose(aw, session):
    (row,) = access.search_resources(session, "MB-HOTRO")

    assert row == {
        "code": "MB-HOTRO",
        "name": "Tài nguyên MB-HOTRO",
        "type": "shared_mailbox",
        "sensitivity": "normal",
        "department": "IT",
    }


def test_company_wide_resource_has_no_department(aw, session):
    row = access.search_resources(session, "chung")[0]

    assert (row["code"], row["department"]) == ("CHUNG", None)


def test_search_result_count_is_capped(aw, owner_session, session):
    for index in range(15):
        add_resource(owner_session, f"BULK-{index:02d}", aw.owner, aw.kd)
    owner_session.commit()

    assert len(access.search_resources(session, "bulk")) == access.MAX_SEARCH_RESULTS


@pytest.mark.parametrize("query", ["", "   ", "---"])
def test_search_needs_some_words(aw, session, query):
    with pytest.raises(DomainError) as error:
        access.search_resources(session, query)
    assert error.value.code == "invalid_query"


def test_overlong_query_is_cut_not_rejected(aw, session):
    assert access.search_resources(session, "zz" * 500) == []


def test_list_my_access_shows_only_my_memberships(aw, owner_session, session, frozen_clock):
    conversation = conversation_for(owner_session, aw.alice)
    ctx = agent_login_ctx(aw.alice, conversation)
    access.request_access(
        session,
        ctx,
        resource_code="KT-CHUNGTU",
        justification="Cần chứng từ để làm việc.",
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )
    bob_account = owner_session.scalars(
        select(Account).where(Account.employee_id == aw.bob.id)
    ).one()
    owner_session.add(
        GroupMembership(
            group_id=aw.resources["CHUNG"].access_group_id,
            account_id=bob_account.id,
            granted_at=frozen_clock.now(),
            granted_via="seed",
        )
    )
    owner_session.commit()

    mine = access.list_my_access(session, ctx)

    assert [(row["code"], row["granted_via"]) for row in mine] == [("KT-CHUNGTU", "self_service")]
    assert set(mine[0]) == {"code", "name", "type", "sensitivity", "granted_via", "granted_at"}


def test_list_my_access_without_a_requester_is_empty(aw, session):
    assert access.list_my_access(session, ActionContext(channel="agent")) == []
