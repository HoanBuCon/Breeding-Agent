import pytest
from access_rows import add_resource, agent_login_ctx, build_access_world, conversation_for
from sqlalchemy import select

from helpdesk.core.errors import DomainError
from helpdesk.models.access import GroupMembership
from helpdesk.models.org import Account
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.requests import access


@pytest.fixture
def aw(owner_session):
    return build_access_world(owner_session)


def codes(rows):
    return [row["code"] for row in rows]


def test_search_matches_codes_and_names_loosely_in_a_stable_order(aw, session):
    def found(query):
        return codes(access.search_resources(session, query))

    assert found("TAI NGUYEN kd-hopdong") == ["KD-HOPDONG"]
    assert found("tài nguyên kd-baogia") == ["KD-BAOGIA"]
    assert found("kd") == ["KD-BAOGIA", "KD-HOPDONG", "KD-REPO"]
    assert found("chung")[0] == "CHUNG" and "KT-CHUNGTU" in found("chung")
    assert found("hopdog") == ["KD-HOPDONG"]
    assert found("zzzzqqqq") == []
    with pytest.raises(DomainError) as error:
        found("---")
    assert error.value.code == "invalid_query"


def test_search_reports_what_the_agent_needs_to_choose(aw, session):
    (row,) = access.search_resources(session, "MB-HOTRO")

    assert row == {
        "code": "MB-HOTRO",
        "name": "Tài nguyên MB-HOTRO",
        "type": "shared_mailbox",
        "sensitivity": "normal",
        "department": "IT",
    }


def test_search_result_count_is_capped(aw, owner_session, session):
    for index in range(15):
        add_resource(owner_session, f"BULK-{index:02d}", aw.owner, aw.kd)
    owner_session.commit()

    assert len(access.search_resources(session, "bulk")) == access.MAX_SEARCH_RESULTS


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
