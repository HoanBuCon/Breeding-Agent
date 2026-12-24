"""Joiner, mover, leaver and the administrator's unlock with the accounts in an external system
(FR-IDP-06, 07), and changes of privileged accounts (FR-IDP-14)."""

import pytest
from company_rows import START
from external_people_rows import NEWCOMER_PHONE, ExternalPeople
from external_rows import GRANT_GROUP, External
from people_rows import ALICE_GROUPS
from sqlalchemy import delete, update

from helpdesk.core.directory import DirectoryRejectedError, TemporaryDirectoryError
from helpdesk.core.errors import DomainError
from helpdesk.models.access import GroupMembership
from helpdesk.models.integration import ExternalOperation
from helpdesk.models.itsm import ApprovalRequest, Ticket, TicketEvent
from helpdesk.models.org import Account, Employee, RegisteredDevice
from helpdesk.services.identity import phone
from helpdesk.services.integration.identity_operations import (
    MANUAL_CHECK_INTERVAL,
    Observation,
)

DOWN = TemporaryDirectoryError("máy chủ bận")


# FR-IDP-06: joiner


def test_onboarding_creates_the_account_there_and_then_writes_it_down(
    company: ExternalPeople,
) -> None:
    done = company.onboard()

    assert done.status == "done"
    assert company.directory.writes == [
        "create_account",
        "join_groups",
        "set_temporary_password",
        "enable_account",  # only after everything else
    ]
    remote = company.new_remote
    assert remote.enabled is True
    assert remote.must_change_password is True
    assert remote.employee_code == company.newcomer.code
    assert remote.groups == {"GRP-KD-ALL", "GRP-RES-CHUNG"}
    assert company.held(company.newcomer) == ["GRP-KD-ALL", "GRP-RES-CHUNG"]
    assert company.employee(company.newcomer).employment_status == "active"
    assert company.account(company.newcomer).status == "active"
    assert company.delivered_passwords() == [remote.password]
    assert company.cases() == ["joiner"]
    assert done.added_groups == ["GRP-KD-ALL", "GRP-RES-CHUNG"]
    assert done.ticket_number is not None
    assert len(company.audits("jml.onboard")) == 1


def test_nothing_is_written_down_until_it_is_confirmed(company: ExternalPeople) -> None:
    company.directory.failures["enable_account"] = DOWN

    pending = company.onboard()

    assert pending.status == "pending"
    assert pending.added_groups == []
    assert company.employee(company.newcomer).employment_status == "pre_hire"
    assert company.account(company.newcomer).status == "not_provisioned"
    assert company.cases() == []
    assert company.delivered_passwords() == []

    company.directory.failures.clear()
    company.work()

    assert company.employee(company.newcomer).employment_status == "active"
    assert company.delivered_passwords() == [company.new_remote.password]
    assert company.cases() == ["joiner"]


def test_a_second_click_while_pending_makes_no_second_operation(company: ExternalPeople) -> None:
    company.directory.failures["enable_account"] = DOWN
    company.onboard()
    sent = len(company.directory.writes)

    again = company.onboard()

    assert again.status == "pending"
    assert len(company.operations_of("onboard")) == 1
    assert len(company.directory.writes) == sent


@pytest.mark.parametrize("refused", [False, True], ids=["done", "refused-over-there"])
def test_the_new_phone_is_not_kept_once_the_operation_ends(
    company: ExternalPeople, refused: bool
) -> None:
    company.owner.execute(
        delete(RegisteredDevice).where(RegisteredDevice.employee_id == company.newcomer.id)
    )
    company.owner.commit()
    if refused:
        company.directory.failures["create_account"] = DirectoryRejectedError("đã dùng")

    answer = company.onboard(phone=NEWCOMER_PHONE)

    assert answer.status == ("failed" if refused else "done")
    assert answer.ticket_number is not None
    params = company.operations_of("onboard")[0].params
    assert "phone_number" not in params
    assert "phone_token_hash" not in params


# FR-IDP-06: mover


def test_a_move_is_written_down_only_once_confirmed(company: ExternalPeople) -> None:
    company.directory.failures["join_groups"] = DOWN

    pending = company.transfer()

    assert pending.status == "pending"
    assert company.department_of(company.alice) == "KT"
    assert set(company.held()) == set(ALICE_GROUPS)

    company.directory.failures.clear()
    company.work()

    expected = {"GRP-KD-ALL", "GRP-RES-CHUNG", "GRP-RES-KD-BAOGIA"}
    assert company.remote.groups == expected
    assert set(company.held()) == expected
    assert company.department_of(company.alice) == "KD"
    assert company.cases() == ["mover"]


def test_nothing_else_changes_a_person_who_is_being_moved(company: ExternalPeople) -> None:
    company.directory.failures["join_groups"] = DOWN
    company.transfer()

    with pytest.raises(DomainError) as other_department:
        company.transfer("NS")
    with pytest.raises(DomainError) as leaver:
        company.offboard()
    result = company.unlock() if company.account().status == "locked" else company.reset()

    assert other_department.value.code == "operation_pending"
    assert leaver.value.code == "operation_pending"
    assert result.content["data"]["code"] == "operation_pending"
    assert len(company.rows(ExternalOperation)) == 1


def test_a_person_with_a_change_pending_is_not_moved(company: ExternalPeople) -> None:
    company.directory.failures["end_sessions"] = DOWN
    company.reset()

    with pytest.raises(DomainError) as refused:
        company.transfer()

    assert refused.value.code == "operation_pending"


# FR-IDP-06: leaver


def test_a_leaver_is_disabled_signed_out_and_emptied_in_both_places(
    company: ExternalPeople,
) -> None:
    done = company.offboard()

    assert done.status == "done"
    remote = company.remote
    assert (remote.enabled, remote.sessions, remote.groups) == (False, 0, set())
    assert company.held() == []
    assert company.account().status == "disabled"
    assert company.employee(company.alice).employment_status == "terminated"
    assert company.cases() == ["leaver"]
    assert company.directory.writes == ["disable_account", "leave_all_groups"]


def test_br_12_holds_over_there_too(company: ExternalPeople) -> None:
    """A group that stays over there means the leaver is not done."""
    company.directory.hook = lambda operation, username, phase: (
        company.directory.accounts[username].groups.add(GRANT_GROUP)
        if (operation, phase) == ("leave_all_groups", "after")
        else None
    )

    pending = company.offboard()

    assert pending.status == "pending"
    assert company.employee(company.alice).employment_status == "active"


def test_a_leaver_who_never_had_an_account_is_done_here(company: ExternalPeople) -> None:
    company.owner.execute(
        update(Account)
        .where(Account.employee_id == company.alice.id)
        .values(status="not_provisioned")
    )
    company.owner.commit()

    done = company.offboard()

    assert done.status == "done"
    assert company.directory.calls == []


# FR-IDP-07: unlock from the IT portal


def test_a_login_lock_is_cleared_there(company: ExternalPeople) -> None:
    company.lock_alice()
    company.lock_here("failed_logins")

    done = company.admin_unlock()

    assert done.status == "done"
    assert done.account_status == "active"
    assert company.remote.locked_out is False
    assert company.directory.writes == ["clear_failed_logins"]
    assert len(company.audits("account.release_login_lock")) == 1


def test_a_hold_opens_only_with_a_new_password_to_be_chosen(company: ExternalPeople) -> None:
    company.lock_here("security_hold")
    company.remote.enabled = False

    done = company.admin_unlock()

    assert done.status == "done"
    assert company.remote.enabled is True
    assert company.remote.must_change_password is True
    assert company.directory.writes == [
        "require_password_change",
        "end_sessions",
        "clear_failed_logins",
        "enable_account",
    ]
    assert company.account().lock_reason is None
    assert company.account().must_change_password is True
    assert len(company.audits("account.release_security_hold")) == 1


def test_only_it_admin_releases_a_hold_there(company: ExternalPeople) -> None:
    company.lock_here("security_hold")
    company.remote.enabled = False
    company.owner.execute(
        update(Employee).where(Employee.id == company.people.hr.id).values(role="it_agent")
    )
    company.owner.commit()

    response = company.admin_unlock(by=company.people.hr)

    assert response.status_code == 403
    assert company.directory.writes == []
    assert company.remote.enabled is False


def test_the_record_of_a_hold_stays_until_it_is_confirmed(company: ExternalPeople) -> None:
    company.lock_here("security_hold")
    company.remote.enabled = False
    company.directory.failures["enable_account"] = DOWN

    pending = company.admin_unlock()

    assert pending.status == "pending"
    assert pending.account_status is None
    assert company.account().lock_reason == "security_hold"

    company.directory.failures.clear()
    company.work()

    assert company.account().lock_reason is None


# FR-IDP-14: privileged accounts


def ticket_of(rows: list[Ticket], number: str | None) -> Ticket:
    return next(row for row in rows if row.number == number)


def make_privileged(external: External) -> None:
    external.owner.execute(
        update(Account).where(Account.employee_id == external.alice.id).values(is_privileged=True)
    )
    external.owner.commit()


def test_joiners_movers_and_leavers_never_reach_a_privileged_account(
    company: ExternalPeople,
) -> None:
    """BR-11 refuses before anything is recorded."""
    company.make_privileged(company.alice)

    response = company.offboard()

    assert response.status_code == 403
    assert company.rows(ExternalOperation) == []
    assert company.directory.calls == []


def test_an_unlock_of_a_privileged_account_is_handed_to_an_admin(company: ExternalPeople) -> None:
    company.make_privileged(company.alice)
    company.lock_here("failed_logins")

    response = company.admin_unlock()

    assert response.status == "manual"
    ticket = ticket_of(company.rows(Ticket), response.ticket_number)
    assert (ticket.assigned_group, ticket.status) == ("IT_ADMIN", "new")
    assert company.directory.calls == []
    (operation,) = company.rows(ExternalOperation)
    assert (operation.state, operation.attempts) == ("manual", 0)
    assert company.account().status == "locked"
    assert company.audits("account.release_login_lock") == []
    assert len(company.audits("account.release_login_lock", "error")) == 1
    company.work()
    assert company.directory.calls == []


def test_a_privileged_lock_the_copy_does_not_know_of_is_still_handed_over(
    company: ExternalPeople,
) -> None:
    company.make_privileged(company.alice)

    assert company.admin_unlock().status == "manual"


def test_a_revoke_by_hand_stays_listed_and_keeps_one_ticket_until_it_ends(
    external: External,
) -> None:
    external.hold()
    make_privileged(external)

    first = external.revoke()

    assert first.status == "manual"
    assert external.revoke().ticket_number == first.ticket_number
    assert GRANT_GROUP in external.groups()
    assert external.directory.calls == []
    external.owner.execute(
        update(Ticket).where(Ticket.number == first.ticket_number).values(status="cancelled")
    )
    external.owner.commit()
    assert external.revoke().ticket_number != first.ticket_number


def test_a_grant_to_a_privileged_account_is_not_executed(external: External) -> None:
    make_privileged(external)

    result = external.grant()

    assert result.content["data"]["code"] == "manual_required"
    assert result.content["data"]["ticket_number"]
    assert external.directory.calls == []
    assert GRANT_GROUP not in external.groups()
    assert external.invocation("request_access").natural_key is None


# FR-IDP-14: the change made by hand is confirmed by reading it back


def work_ticket(company: ExternalPeople, number: str) -> None:
    company.owner.execute(
        update(Ticket).where(Ticket.number == number).values(status="in_progress")
    )
    company.owner.commit()


def state_of(company: ExternalPeople) -> str:
    (operation,) = company.rows(ExternalOperation)
    return operation.state


@pytest.fixture
def waiting(company: ExternalPeople) -> tuple[ExternalPeople, str]:
    """A login lock of a privileged account waits for an IT admin, who has taken the ticket."""
    company.make_privileged(company.alice)
    company.lock_here("failed_logins")
    company.remote.locked_out = True
    number = company.admin_unlock().ticket_number
    work_ticket(company, number)
    return company, number


def test_resolving_before_it_is_done_changes_nothing_and_says_what_is_missing(waiting) -> None:
    company, number = waiting

    with pytest.raises(DomainError) as refused:
        company.resolve(number)

    assert refused.value.code == "manual_not_confirmed"
    assert "mở khóa đăng nhập" in refused.value.message
    assert ticket_of(company.rows(Ticket), number).status == "in_progress"
    assert state_of(company) == "manual"
    assert company.account().status == "locked"


def test_resolving_once_it_shows_writes_it_down(waiting) -> None:
    company, number = waiting
    company.remote.locked_out = False

    company.resolve(number)

    assert ticket_of(company.rows(Ticket), number).status == "resolved"
    assert state_of(company) == "done"
    assert company.account().status == "active"
    assert len(company.audits("account.release_login_lock")) == 1
    assert company.directory.writes == []


def test_only_an_it_admin_confirms(waiting) -> None:
    company, number = waiting
    company.remote.locked_out = False
    company.owner.execute(
        update(Employee).where(Employee.id == company.people.hr.id).values(role="it_agent")
    )
    company.owner.commit()

    with pytest.raises(DomainError) as refused:
        company.resolve(number, by=company.people.hr)

    assert refused.value.code == "manual_admin_only"
    assert state_of(company) == "manual"
    assert ticket_of(company.rows(Ticket), number).status == "in_progress"


def test_an_unreadable_system_keeps_the_ticket_open(waiting) -> None:
    company, number = waiting
    company.directory.failures["inspect_account"] = DOWN

    with pytest.raises(TemporaryDirectoryError):
        company.resolve(number)

    assert ticket_of(company.rows(Ticket), number).status == "in_progress"
    assert state_of(company) == "manual"


def test_an_approval_is_executed_only_once_the_group_shows(company: ExternalPeople) -> None:
    company.owner.execute(delete(GroupMembership))
    company.owner.commit()
    company.remote.groups.clear()
    approval = company.file_approval()
    company.make_privileged(company.alice)
    number = company.decide(approval.number).manual_ticket_number
    work_ticket(company, number)

    with pytest.raises(DomainError):
        company.resolve(number)
    (row,) = [r for r in company.rows(ApprovalRequest) if r.number == approval.number]
    assert row.status == "approved"
    assert company.directory.writes == []
    company.remote.groups.add("GRP-RES-KD-BAOGIA")
    company.resolve(number)

    (row,) = [r for r in company.rows(ApprovalRequest) if r.number == approval.number]
    assert row.status == "executed"
    assert "GRP-RES-KD-BAOGIA" in company.held()
    (operation,) = company.rows(ExternalOperation)
    assert operation.params["ticket_number"] == number


def manual_grant(external: External, ticket_status: str | None = None) -> str:
    """Alice is privileged; her request waits for an IT admin. Returns the ticket number."""
    external.directory.accounts[external.account().username].privileged = True
    make_privileged(external)
    number = external.grant().content["data"]["ticket_number"]
    if ticket_status:
        external.owner.execute(
            update(Ticket).where(Ticket.number == number).values(status=ticket_status)
        )
        external.owner.commit()
    return number


def test_the_worker_confirms_a_ticket_resolved_elsewhere(external: External) -> None:
    number = manual_grant(external)
    external.operations.work(lambda: None)
    assert external.directory.calls.count("inspect_account") == 0  # the ticket is still open
    external.owner.execute(update(Ticket).where(Ticket.number == number).values(status="resolved"))
    external.owner.commit()

    external.operations.work(lambda: None)
    external.operations.work(lambda: None)

    assert external.operation.state == "manual"
    assert GRANT_GROUP in (external.operation.last_error or "")
    assert GRANT_GROUP not in external.groups()
    assert external.directory.calls.count("inspect_account") == 1
    ticket = ticket_of(external.tickets(), number)
    notes = [e for e in external.rows(TicketEvent) if e.ticket_id == ticket.id]
    assert [e.event_type for e in notes].count("comment") == 1

    external.remote.groups.add(GRANT_GROUP)
    external.clock.advance(MANUAL_CHECK_INTERVAL)
    external.operations.work(lambda: None)

    assert external.operation.state == "done"
    assert GRANT_GROUP in external.groups()


def test_signing_in_before_the_ticket_is_resolved_leaves_the_grant_to_its_ticket(
    external: External,
) -> None:
    number = manual_grant(external)
    external.remote.groups.add(GRANT_GROUP)
    account = external.account()
    found = external.directory.inspect_account(account.username)
    seen = Observation(external.alice.id, account.id, found, external.clock.now())
    with external.rc.session_factory() as session:
        external.operations.refresher(seen)(session)
        session.commit()
    external.owner.execute(update(Ticket).where(Ticket.number == number).values(status="resolved"))
    external.owner.commit()

    external.operations.work(lambda: None)

    assert external.operation.state == "done"
    assert external.groups()[GRANT_GROUP] == "self_service"


def test_a_reset_made_by_hand_is_written_down_without_a_delivery(external: External) -> None:
    external.directory.accounts[external.account().username].privileged = True
    number = external.reset().content["data"]["ticket_number"]
    external.remote.must_change_password = True
    external.owner.execute(update(Ticket).where(Ticket.number == number).values(status="resolved"))
    external.owner.commit()

    external.operations.work(lambda: None)

    assert external.operation.state == "done"
    assert external.account().must_change_password
    assert external.delivered_passwords() == []


def test_a_change_the_rules_no_longer_allow_is_not_written_down(external: External) -> None:
    manual_grant(external, "resolved")
    external.remote.groups.add(GRANT_GROUP)
    external.owner.execute(
        update(Employee)
        .where(Employee.id == external.alice.id)
        .values(employment_status="terminated")
    )
    external.owner.commit()

    external.operations.work(lambda: None)

    assert external.operation.state == "manual"
    assert GRANT_GROUP not in external.groups()


def test_somebody_privileged_over_there_only_is_handed_over_too(external: External) -> None:
    external.directory.accounts[external.account().username].privileged = True

    result = external.grant()

    assert result.content["data"]["code"] == "manual_required"
    assert external.directory.writes == []


def test_an_account_missing_over_there_is_not_taken_for_privileged(external: External) -> None:
    del external.directory.accounts[external.account().username]

    result = external.grant()

    assert result.content["data"]["code"] != "manual_required"
    assert external.rows(ExternalOperation) == []


def test_a_phone_somebody_else_uses_is_refused_before_anything_is_sent(
    company: ExternalPeople,
) -> None:
    company.owner.execute(
        delete(RegisteredDevice).where(RegisteredDevice.employee_id == company.newcomer.id)
    )
    company.owner.add(
        RegisteredDevice(
            employee_id=company.people.hr.id,
            kind="phone",
            address="+84 900 000 302",
            is_active=True,
            registered_at=START,
        )
    )
    company.owner.commit()

    with pytest.raises(DomainError) as refused:
        company.onboard(phone=NEWCOMER_PHONE)

    assert refused.value.code == "phone_number_unavailable"
    assert company.operations_of("onboard") == []
    assert company.directory.writes == []


def test_the_phone_of_a_new_hire_still_being_made_is_taken(company: ExternalPeople) -> None:
    company.owner.execute(
        delete(RegisteredDevice).where(RegisteredDevice.employee_id == company.newcomer.id)
    )
    company.owner.commit()
    company.directory.failures["enable_account"] = DOWN
    company.onboard(phone=NEWCOMER_PHONE)

    with pytest.raises(DomainError) as refused:
        phone.require_free_number(company.owner, NEWCOMER_PHONE, employee_id=company.alice.id)

    assert refused.value.code == "phone_number_unavailable"
