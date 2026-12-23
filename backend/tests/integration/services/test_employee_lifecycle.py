"""SV-09..11 (FR-JML, BR-11, BR-12) against the database."""

import threading

import pytest
from access_rows import portal_ctx
from people_rows import ALICE_GROUPS, build_people_world, groups_of, join
from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.db import lock_employee_quota
from helpdesk.core.errors import DomainError, ForbiddenError, NotFoundError
from helpdesk.core.rng import SeededRng
from helpdesk.models.audit import AuditLog
from helpdesk.models.catalog import CatalogItem, JmlRequest
from helpdesk.models.itsm import Ticket
from helpdesk.models.org import Account, Department, DeviceMessage, Employee, RegisteredDevice
from helpdesk.policy.engine import PolicyEngine
from helpdesk.seed.spec import COMMON_GROUP
from helpdesk.services.identity import account_state, authentication
from helpdesk.services.identity.accounts import TEMP_PASSWORD_PREFIX
from helpdesk.services.people import employee_lifecycle
from helpdesk.services.requests import access


@pytest.fixture
def pw(owner_session):
    return build_people_world(owner_session)


@pytest.fixture
def run(app_engine, frozen_clock):
    """Call one operation in its own transaction, as the API does."""

    def call(operation, who, *args, **kwargs):
        with Session(app_engine, expire_on_commit=False) as session, session.begin():
            return operation(
                session,
                portal_ctx(who),
                *args,
                policy=PolicyEngine(frozen_clock),
                clock=frozen_clock,
                **kwargs,
            )

    return call


def onboard(run, who, code):
    return run(employee_lifecycle.onboard, who, code, rng=SeededRng(1))


def account_of(session, employee):
    session.expire_all()
    return session.scalars(select(Account).where(Account.employee_id == employee.id)).first()


def employee_row(session, employee):
    session.expire_all()
    return session.get_one(Employee, employee.id)


def audits(session, action):
    session.expire_all()
    query = select(AuditLog).where(AuditLog.action == action).order_by(AuditLog.id)
    return list(session.scalars(query))


def test_the_company_wide_group_is_the_one_the_seed_gives_everyone():
    assert access.COMPANY_WIDE_GROUP_CODE == COMMON_GROUP


def test_onboarding_activates_the_person_and_sends_the_password_to_their_device_only(
    pw, run, owner_session
):
    result = onboard(run, pw.hr, "NV0302")

    assert result.ok
    assert result.data["added_groups"] == ["GRP-KD-ALL", "GRP-RES-CHUNG"]
    assert groups_of(owner_session, pw.newcomer) == ["GRP-KD-ALL", "GRP-RES-CHUNG"]
    account = account_of(owner_session, pw.newcomer)
    assert (account.status, account.must_change_password) == ("active", True)
    assert account.password_hash and account.password_changed_at
    assert employee_row(owner_session, pw.newcomer).employment_status == "active"
    (message,) = owner_session.scalars(select(DeviceMessage.body))
    password = message.removeprefix(TEMP_PASSWORD_PREFIX).split("\n")[0]
    (row,) = audits(owner_session, "jml.onboard")
    assert (row.outcome, row.actor_id, row.target_id) == ("success", pw.hr.id, pw.newcomer.id)
    assert password not in str(result.data) + str(row.details)
    ticket = owner_session.scalars(select(Ticket)).one()
    assert (ticket.type, ticket.service_code, ticket.status) == ("jml", "SV-09", "resolved")
    assert (ticket.requester_id, ticket.number[:4]) == (pw.hr.id, "REQ-")
    case = owner_session.scalars(select(JmlRequest)).one()
    assert (case.kind, case.status, case.requested_by_id) == ("joiner", "completed", pw.hr.id)


def test_onboarding_twice_is_a_business_error_and_sends_nothing_more(pw, run, owner_session):
    onboard(run, pw.hr, "NV0302")

    with pytest.raises(DomainError) as raised:
        onboard(run, pw.hr, "NV0302")

    assert raised.value.code == "not_pre_hire"
    assert len(list(owner_session.scalars(select(DeviceMessage)))) == 1


def test_onboarding_without_a_registered_device_writes_nothing(pw, run, owner_session):
    owner_session.scalars(
        select(RegisteredDevice).where(RegisteredDevice.employee_id == pw.newcomer.id)
    ).one().is_active = False
    owner_session.commit()

    with pytest.raises(DomainError) as raised:
        onboard(run, pw.hr, "NV0302")

    assert raised.value.code == "no_registered_device"
    assert "thiết bị" in raised.value.message
    assert employee_row(owner_session, pw.newcomer).employment_status == "pre_hire"
    assert account_of(owner_session, pw.newcomer).status == "not_provisioned"
    assert list(owner_session.scalars(select(Ticket))) == []


def test_onboarding_creates_the_account_row_when_the_profile_has_none(pw, run, owner_session):
    owner_session.delete(account_of(owner_session, pw.newcomer))
    owner_session.commit()

    assert onboard(run, pw.hr, "NV0302").ok

    account = account_of(owner_session, pw.newcomer)
    assert (account.username, account.status) == ("nv0302", "active")


def test_a_head_cannot_onboard_and_the_attempt_is_audited(pw, run, owner_session):
    result = onboard(run, pw.bob, "NV0302")

    assert (result.ok, result.decision.rule_ids) == (False, ("BR-11",))
    assert employee_row(owner_session, pw.newcomer).employment_status == "pre_hire"
    (row,) = audits(owner_session, "jml.onboard")
    assert (row.outcome, row.actor_id, row.rule_ids) == ("denied", pw.bob.id, ["BR-11"])


def test_a_transfer_swaps_the_department_groups_and_keeps_the_others(pw, run, owner_session):
    result = run(employee_lifecycle.transfer, pw.hr, "NV0001", "NS")

    assert result.data["removed_groups"] == ["GRP-KT-ALL", "GRP-RES-KT-CHUNGTU"]
    assert result.data["added_groups"] == ["GRP-NS-ALL"]
    assert groups_of(owner_session, pw.alice) == [
        "GRP-NS-ALL",
        "GRP-RES-CHUNG",
        "GRP-RES-KD-BAOGIA",
    ]
    moved = employee_row(owner_session, pw.alice)
    ns = owner_session.scalars(select(Department).where(Department.code == "NS")).one()
    assert moved.department_id == ns.id
    case = owner_session.scalars(select(JmlRequest)).one()
    assert (case.kind, case.target_department_id) == ("mover", ns.id)
    assert audits(owner_session, "jml.transfer")[0].outcome == "success"


def test_a_transfer_points_the_manager_at_the_new_head(pw, run, owner_session):
    run(employee_lifecycle.transfer, pw.hr, "NV0001", "BGD")

    assert employee_row(owner_session, pw.alice).manager_id == pw.access.director.id


def test_a_transfer_to_the_same_department_is_refused(pw, run, owner_session):
    with pytest.raises(DomainError) as raised:
        run(employee_lifecycle.transfer, pw.hr, "NV0001", "KT")

    assert raised.value.code == "already_in_department"
    assert groups_of(owner_session, pw.alice) == ALICE_GROUPS


def test_a_department_head_is_not_transferred(pw, run, owner_session):
    with pytest.raises(DomainError) as raised:
        run(employee_lifecycle.transfer, pw.hr, "NV0002", "NS")

    assert raised.value.code == "is_department_head"


@pytest.mark.parametrize(
    ("code", "department", "error"),
    [("NV0001", "XX", NotFoundError), ("NV9999", "NS", NotFoundError)],
)
def test_unknown_codes_are_not_found(pw, run, code, department, error):
    with pytest.raises(error):
        run(employee_lifecycle.transfer, pw.hr, code, department)


def test_a_person_who_has_not_started_is_not_transferred(pw, run):
    with pytest.raises(DomainError) as raised:
        run(employee_lifecycle.transfer, pw.hr, "NV0302", "NS")

    assert raised.value.code == "employee_not_active"


def test_a_disabled_account_gets_no_new_groups_by_transfer(pw, run, owner_session):
    account_of(owner_session, pw.alice).status = "disabled"
    owner_session.commit()

    with pytest.raises(DomainError) as raised:
        run(employee_lifecycle.transfer, pw.hr, "NV0001", "NS")

    assert raised.value.code == "account_not_usable"


@pytest.mark.parametrize("who", ["hr", "bob"])
def test_offboarding_disables_removes_every_group_and_ends_sessions(
    pw, run, owner_session, frozen_clock, who
):
    stamp = authentication.password_stamp(account_of(owner_session, pw.alice))
    with Session(owner_session.get_bind()) as session:
        assert authentication.session_account(session, pw.alice.id, stamp) is not None

    result = run(employee_lifecycle.offboard, getattr(pw, who), "NV0001")

    assert result.data["removed_groups"] == ALICE_GROUPS
    assert groups_of(owner_session, pw.alice) == []
    account = account_of(owner_session, pw.alice)
    assert (account.status, account.disabled_at) == ("disabled", frozen_clock.now())
    gone = employee_row(owner_session, pw.alice)
    assert (gone.employment_status, gone.end_date.isoformat()) == ("terminated", "2026-01-05")
    with Session(owner_session.get_bind()) as session:
        assert authentication.session_account(session, pw.alice.id, stamp) is None
    (row,) = audits(owner_session, "jml.offboard")
    assert (row.outcome, row.actor_id) == ("success", getattr(pw, who).id)
    ticket = owner_session.scalars(select(Ticket)).one()
    assert (ticket.service_code, ticket.status, ticket.requester_id) == (
        "SV-11",
        "resolved",
        getattr(pw, who).id,
    )


def test_offboarding_twice_is_a_business_error(pw, run, owner_session):
    run(employee_lifecycle.offboard, pw.hr, "NV0001")

    with pytest.raises(DomainError) as raised:
        run(employee_lifecycle.offboard, pw.hr, "NV0001")

    assert raised.value.code == "nothing_to_offboard"
    assert len(list(owner_session.scalars(select(JmlRequest)))) == 1


def test_a_person_marked_as_gone_whose_access_stayed_can_still_be_cleaned_up(
    pw, run, owner_session
):
    employee_row(owner_session, pw.alice).employment_status = "terminated"
    owner_session.commit()

    assert run(employee_lifecycle.offboard, pw.hr, "NV0001").ok
    assert groups_of(owner_session, pw.alice) == []


def test_a_new_hire_is_not_offboarded(pw, run):
    with pytest.raises(DomainError) as raised:
        run(employee_lifecycle.offboard, pw.hr, "NV0302")

    assert raised.value.code == "nothing_to_offboard"


@pytest.mark.parametrize(
    ("code", "expected"), [("NV0002", "trưởng phòng Kế toán"), ("NV0101", "KD-BAOGIA")]
)
def test_offboarding_waits_for_the_handover(pw, run, owner_session, code, expected):
    with pytest.raises(DomainError) as raised:
        run(employee_lifecycle.offboard, pw.hr, code)

    assert raised.value.code == "handover_required"
    assert expected in raised.value.message
    assert list(owner_session.scalars(select(Ticket))) == []


def test_offboarding_waits_for_the_handover_of_catalogue_approval(pw, run, owner_session):
    owner_session.add(
        CatalogItem(
            code="SW-X",
            kind="software",
            name="X",
            vendor="v",
            aliases="",
            policy="approval_required",
            policy_note="n",
            subcategory="install_request",
            owner_employee_id=pw.alice.id,
        )
    )
    owner_session.commit()

    with pytest.raises(DomainError) as raised:
        run(employee_lifecycle.offboard, pw.hr, "NV0001")

    assert "SW-X" in raised.value.message


def test_br_12_rolls_everything_back_when_a_group_stays(pw, run, owner_session, monkeypatch):
    monkeypatch.setattr(employee_lifecycle, "_leave_groups", lambda *args: [])

    with pytest.raises(DomainError) as raised:
        run(employee_lifecycle.offboard, pw.hr, "NV0001")

    assert raised.value.code == "offboarding_incomplete"
    assert account_of(owner_session, pw.alice).status == "active"
    assert employee_row(owner_session, pw.alice).employment_status == "active"
    assert list(owner_session.scalars(select(Ticket))) == []
    assert audits(owner_session, "jml.offboard") == []


def test_br_12_rolls_back_when_the_account_stays_enabled(pw, run, owner_session, monkeypatch):
    monkeypatch.setattr(account_state, "disable", lambda *args: None)

    with pytest.raises(DomainError) as raised:
        run(employee_lifecycle.offboard, pw.hr, "NV0001")

    assert raised.value.code == "offboarding_incomplete"
    assert groups_of(owner_session, pw.alice) == ALICE_GROUPS


def test_an_it_administrator_is_refused_and_the_attempt_is_audited(pw, run, owner_session):
    result = run(employee_lifecycle.offboard, pw.hr, "NV0003")

    assert (result.ok, result.decision.reason) == (False, "jml_target_protected")
    assert account_of(owner_session, pw.carol).status == "active"
    assert audits(owner_session, "jml.offboard")[0].outcome == "denied"


def test_a_stranger_learns_nothing_about_unknown_codes(pw, run):
    result = run(employee_lifecycle.offboard, pw.alice, "NV9999")

    assert result.decision.reason == "jml_not_allowed"


def test_two_people_offboarding_at_once_leave_one_result(pw, run, owner_session):
    outcomes: list[str] = []
    barrier = threading.Barrier(2)

    def attempt(who):
        barrier.wait()
        try:
            outcomes.append("ok" if run(employee_lifecycle.offboard, who, "NV0001").ok else "no")
        except DomainError as error:
            outcomes.append(error.code)

    threads = [threading.Thread(target=attempt, args=(who,)) for who in (pw.hr, pw.bob)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert sorted(outcomes) == ["nothing_to_offboard", "ok"]
    assert len(list(owner_session.scalars(select(Ticket)))) == 1


def test_offboarding_waits_for_a_request_of_that_person_still_in_progress(pw, run, app_engine):
    """A grant holds only the quota lock of the requester: without it, access added by that
    request could survive the offboarding (BR-12)."""
    finished = threading.Event()

    def offboard():
        run(employee_lifecycle.offboard, pw.hr, "NV0001")
        finished.set()

    thread = threading.Thread(target=offboard)
    with Session(app_engine) as granting:
        lock_employee_quota(granting, pw.alice.id)
        thread.start()
        finished_too_early = finished.wait(timeout=2)
        granting.rollback()
    thread.join(timeout=30)

    assert (finished_too_early, finished.is_set()) == (False, True)


def listed(app_engine, who, **kwargs):
    with Session(app_engine) as session:
        rows, total = employee_lifecycle.list_people(session, portal_ctx(who), **kwargs)
    return {row["employee_code"]: row["actions"] for row in rows}, total


def test_hr_sees_everyone_they_may_act_on(pw, app_engine):
    people, total = listed(app_engine, pw.hr)

    assert people["NV0001"] == ["transfer", "offboard"]
    assert people["NV0302"] == ["onboard"]
    assert total == len(people)
    assert not {"NV0003", "NV0301"} & people.keys()  # IT staff and themselves


def test_a_head_sees_their_department_only(pw, app_engine):
    assert listed(app_engine, pw.bob) == ({"NV0001": ["offboard"]}, 1)


def test_privileged_accounts_are_not_listed(pw, app_engine, owner_session):
    account_of(owner_session, pw.alice).is_privileged = True
    owner_session.commit()

    assert "NV0001" not in listed(app_engine, pw.hr)[0]


def test_the_list_is_searched_and_paged(pw, app_engine, monkeypatch):
    assert listed(app_engine, pw.hr, text="0302") == ({"NV0302": ["onboard"]}, 1)
    assert listed(app_engine, pw.hr, text="%")[1] == 0
    people, total = listed(app_engine, pw.hr, limit=1, offset=1)
    assert (list(people), total > 1) == (["NV0002"], True)
    monkeypatch.setattr(employee_lifecycle, "MAX_PAGE_SIZE", 1)
    assert len(listed(app_engine, pw.hr, limit=50)[0]) == 1


def test_others_cannot_list(pw, app_engine):
    with pytest.raises(ForbiddenError):
        listed(app_engine, pw.alice)


def memberships(app_engine, who):
    with Session(app_engine) as session:
        rows = access.list_my_memberships(session, portal_ctx(who))
    return {row["group_code"]: row["removable"] for row in rows}


def revoke(run, who, code):
    return run(access.revoke_own_access, who, code)


def test_the_person_sees_their_groups_and_which_can_be_given_up(pw, app_engine):
    assert memberships(app_engine, pw.alice) == {
        "GRP-KT-ALL": False,
        "GRP-RES-CHUNG": False,
        "GRP-RES-KD-BAOGIA": True,
        "GRP-RES-KT-CHUNGTU": True,
    }


def test_giving_up_a_resource_removes_that_one_group_with_ticket_and_audit(pw, run, owner_session):
    result = revoke(run, pw.alice, "kd-baogia")

    assert result.ok
    assert groups_of(owner_session, pw.alice) == [
        "GRP-KT-ALL",
        "GRP-RES-CHUNG",
        "GRP-RES-KT-CHUNGTU",
    ]
    ticket = owner_session.scalars(select(Ticket)).one()
    assert (ticket.service_code, ticket.status, ticket.requester_id) == (
        "SV-05",
        "resolved",
        pw.alice.id,
    )
    (row,) = audits(owner_session, "access.revoke")
    assert (row.outcome, row.actor_id) == ("success", pw.alice.id)
    with pytest.raises(DomainError) as raised:
        revoke(run, pw.alice, "KD-BAOGIA")
    assert raised.value.code == "access_not_held"


def test_another_person_keeps_their_membership(pw, run, owner_session):
    join(owner_session, pw.bob, ["GRP-RES-KD-BAOGIA"])
    owner_session.commit()

    revoke(run, pw.alice, "KD-BAOGIA")
    with pytest.raises(DomainError):
        revoke(run, pw.alice, "KD-BAOGIA")  # only Bob holds it now

    assert groups_of(owner_session, pw.bob) == ["GRP-RES-KD-BAOGIA"]


def test_default_access_stays(pw, run, owner_session):
    with pytest.raises(DomainError) as raised:
        revoke(run, pw.alice, "CHUNG")

    assert raised.value.code == "default_access_not_removable"
    assert groups_of(owner_session, pw.alice) == ALICE_GROUPS


def test_an_unknown_resource_is_not_found(pw, run):
    with pytest.raises(NotFoundError):
        revoke(run, pw.alice, "NOPE")


@pytest.mark.parametrize("status", ["active", "disabled"])
def test_onboarding_refuses_a_profile_whose_account_is_already_in_use(
    pw, run, owner_session, status
):
    account_of(owner_session, pw.newcomer).status = status
    owner_session.commit()

    with pytest.raises(DomainError) as raised:
        onboard(run, pw.hr, "NV0302")

    assert raised.value.code == "account_already_provisioned"


def test_onboarding_refuses_a_user_name_that_is_taken(pw, run, owner_session):
    owner_session.delete(account_of(owner_session, pw.newcomer))
    account_of(owner_session, pw.alice).username = "nv0302"
    owner_session.commit()

    with pytest.raises(DomainError) as raised:
        onboard(run, pw.hr, "NV0302")

    assert raised.value.code == "username_taken"
