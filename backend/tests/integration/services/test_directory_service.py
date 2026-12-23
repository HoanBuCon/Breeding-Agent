import pytest
from access_rows import add_person, agent_login_ctx, build_access_world
from company_rows import add_conversation

from helpdesk.core.errors import DomainError
from helpdesk.policy.context import ActionContext
from helpdesk.services.people import directory


@pytest.fixture
def aw(owner_session):
    world = build_access_world(owner_session)
    for code, name in [
        ("NV0201", "Nguyễn Văn An"),
        ("NV0202", "Nguyễn Thị Bình"),
        ("NV0203", "Lê Quốc Cường"),
    ]:
        add_person(owner_session, code, world.kd, full_name=name, title="Nhân viên kinh doanh")
    gone = add_person(owner_session, "NV0204", world.kd, full_name="Nguyễn Đã Nghỉ")
    gone.employment_status = "terminated"
    owner_session.commit()
    return world


def login(employee):
    return agent_login_ctx(employee, None)


def names(result):
    return [row["full_name"] for row in result["matches"]]


def test_lookup_finds_colleagues_ignoring_case_and_diacritics(aw, session):
    result = directory.lookup_directory(session, login(aw.alice), "NGUYEN VAN an")

    assert names(result) == ["Nguyễn Văn An"]


def test_lookup_returns_only_public_facts(aw, session):
    (row,) = directory.lookup_directory(session, login(aw.alice), "cuong")["matches"]

    assert row == {
        "full_name": "Lê Quốc Cường",
        "department": "Kinh doanh",
        "title": "Nhân viên kinh doanh",
        "email": "nv0203@abc.local",
    }


def test_lookup_skips_people_who_left(aw, session):
    result = directory.lookup_directory(session, login(aw.alice), "da nghi")

    assert result["matches"] == []


def test_lookup_matches_the_email_name_too(aw, session):
    result = directory.lookup_directory(session, login(aw.alice), "nv0203")

    assert names(result) == ["Lê Quốc Cường"]


def test_lookup_that_matches_the_whole_company_returns_nobody(aw, session):
    result = directory.lookup_directory(session, login(aw.alice), "nv0")

    assert result["too_many_matches"] is True
    assert result["matches"] == []
    assert result["match_count"] > directory.MAX_MATCHES


def test_lookup_of_a_few_matches_lists_them(aw, session):
    result = directory.lookup_directory(session, login(aw.alice), "nguyen")

    assert result["too_many_matches"] is False
    assert names(result) == ["Nguyễn Thị Bình", "Nguyễn Văn An"]


@pytest.mark.parametrize("query", ["", "  ", "ab", "a b"])
def test_lookup_needs_a_few_characters(aw, session, query):
    with pytest.raises(DomainError) as error:
        directory.lookup_directory(session, login(aw.alice), query)

    assert error.value.code == "query_too_short"


def test_lookup_needs_a_login_not_only_an_otp(aw, owner_session, session):
    conversation = add_conversation(owner_session, "c-otp", verified=aw.alice)
    verified = ActionContext(
        channel="agent",
        conversation_id=conversation.id,
        verified_employee_id=aw.alice.id,
        identity_level="verified",
    )

    with pytest.raises(DomainError) as error:
        directory.lookup_directory(session, verified, "nguyen")

    assert error.value.code == "login_required"


def test_profile_has_no_device_or_account_data(aw, owner_session, session):
    aw.alice.phone_public = "1001"
    owner_session.commit()

    profile = directory.get_profile(session, login(aw.alice))

    assert profile == {
        "employee_code": aw.alice.code,
        "full_name": aw.alice.full_name,
        "email": aw.alice.email,
        "department": "Kế toán",
        "title": "Staff",
        "manager_name": aw.bob.full_name,
        "phone_public": "1001",
    }


def test_profile_of_nobody_is_refused(aw, session):
    with pytest.raises(DomainError) as error:
        directory.get_profile(session, ActionContext(channel="agent"))

    assert error.value.code == "login_required"
