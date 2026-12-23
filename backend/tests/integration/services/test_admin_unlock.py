"""FR-ACC-03, FR-AUTH-02 / BR-04: only ``it_admin`` opens a locked account, on the portal."""

from datetime import timedelta

import pytest
from access_rows import build_access_world, portal_ctx
from api_support import add_phone, give_account
from sqlalchemy import select

from helpdesk.core.errors import DomainError, ForbiddenError, NotFoundError
from helpdesk.core.rng import SeededRng
from helpdesk.core.security import verify_password
from helpdesk.models.audit import AuditLog
from helpdesk.models.org import Account, DeviceMessage
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.identity import accounts
from helpdesk.services.state_view import SqlStateView

NOTE = "  Đã gọi số nội bộ đã đăng ký và đối chiếu thẻ nhân viên.  "


@pytest.fixture
def aw(owner_session):
    world = build_access_world(owner_session)
    give_account(
        owner_session,
        world.alice,
        status="locked",
        lock_reason="security_hold",
        failed_login_count=2,
    )
    owner_session.commit()
    return world


def account_of(session, employee):
    session.expire_all()
    return session.scalars(select(Account).where(Account.employee_id == employee.id)).one()


def release(session, clock, who, code="NV0001", note=NOTE, reset=False):
    return accounts.admin_unlock(
        session,
        portal_ctx(who),
        code,
        note,
        reset_password=reset,
        policy=PolicyEngine(clock),
        clock=clock,
        rng=SeededRng(1),
    )


def messages(session):
    return [m.body for m in session.scalars(select(DeviceMessage))]


def audits(session, action="account.release_security_hold"):
    query = select(AuditLog).where(AuditLog.action == action)
    return list(session.scalars(query.order_by(AuditLog.id)))


def test_the_admin_releases_the_hold_and_the_password_is_kept(aw, session, frozen_clock):
    before = account_of(session, aw.alice).password_hash

    result = release(session, frozen_clock, aw.world.carol)

    assert result.ok
    account = account_of(session, aw.alice)
    assert (account.status, account.lock_reason, account.failed_login_count) == ("active", None, 0)
    assert (account.password_hash, account.must_change_password) == (before, True)
    assert account.password_changed_at == frozen_clock.now()
    assert messages(session) == []
    (row,) = audits(session)
    assert row.details["credential_reset"] is False
    assert (row.outcome, row.rule_ids, row.target_id) == ("success", ["BR-04"], aw.alice.id)
    assert row.actor_id == aw.world.carol.id
    assert row.details["verification_note"] == NOTE.strip()
    assert row.details["previous_lock_reason"] == "security_hold"


@pytest.mark.parametrize("who", ["agent", "employee"])
def test_anyone_but_the_admin_is_denied_and_audited(aw, owner_session, session, frozen_clock, who):
    actor = aw.world.bob
    if who == "agent":
        actor = aw.owner
        actor.role = "it_agent"
        owner_session.commit()

    result = release(session, frozen_clock, actor)

    assert (result.decision.outcome, result.decision.rule_ids) == ("denied", ("BR-04",))
    assert account_of(session, aw.alice).lock_reason == "security_hold"
    assert [row.outcome for row in audits(session)] == ["denied"]


@pytest.mark.parametrize(
    "state",
    [
        {"status": "active", "lock_reason": None},
        {"status": "disabled", "lock_reason": "security_hold"},
    ],
)
def test_only_a_locked_account_can_be_opened(aw, owner_session, session, frozen_clock, state):
    give_account(owner_session, aw.alice, **state)
    owner_session.commit()

    with pytest.raises(DomainError) as error:
        release(session, frozen_clock, aw.world.carol)

    assert error.value.code == "account_not_locked"
    assert account_of(session, aw.alice).status == state["status"]


def test_a_second_release_is_an_error_not_a_second_audit(aw, session, frozen_clock):
    release(session, frozen_clock, aw.world.carol)

    with pytest.raises(DomainError) as error:
        release(session, frozen_clock, aw.world.carol)

    assert error.value.code == "account_not_locked"
    assert len(audits(session)) == 1


@pytest.mark.parametrize("note", ["   ", "x" * (accounts.MAX_VERIFICATION_NOTE_CHARS + 1)])
def test_the_verification_note_is_required_and_bounded(aw, session, frozen_clock, note):
    with pytest.raises(DomainError) as error:
        release(session, frozen_clock, aw.world.carol, note=note)

    assert error.value.code == "invalid_ticket_text"
    assert account_of(session, aw.alice).lock_reason == "security_hold"


def test_an_unknown_code_is_not_found(aw, session, frozen_clock):
    with pytest.raises(NotFoundError):
        release(session, frozen_clock, aw.world.carol, code="NV9999")


def lock_after_wrong_passwords(owner_session, clock, employee, minutes=10):
    until = clock.now() + timedelta(minutes=minutes)
    give_account(
        owner_session,
        employee,
        status="locked",
        lock_reason="failed_logins",
        failed_login_count=5,
        locked_until=until,
        must_change_password=False,
    )
    owner_session.commit()
    return until


def test_the_list_holds_the_locks_in_force_and_is_for_the_admin(
    aw, owner_session, session, frozen_clock
):
    until = lock_after_wrong_passwords(owner_session, frozen_clock, aw.bob)
    lock_after_wrong_passwords(owner_session, frozen_clock, aw.owner, minutes=0)
    admin = portal_ctx(aw.world.carol)

    rows, total = accounts.list_locked_accounts(session, admin, clock=frozen_clock)

    assert total == 2
    assert [(r["employee_code"], r["lock_reason"], r["locked_until"]) for r in rows] == [
        ("NV0001", "security_hold", None),
        ("NV0002", "failed_logins", until),
    ]
    assert accounts.list_locked_accounts(session, admin, clock=frozen_clock, text="nv0101")[1] == 0
    with pytest.raises(ForbiddenError):
        accounts.list_locked_accounts(session, portal_ctx(aw.bob), clock=frozen_clock)


def test_opening_a_login_lock_early_keeps_the_password_and_the_sessions(
    aw, owner_session, session, frozen_clock
):
    lock_after_wrong_passwords(owner_session, frozen_clock, aw.alice)
    before = account_of(session, aw.alice)
    kept = (before.password_hash, before.password_changed_at, False)

    assert release(session, frozen_clock, aw.world.carol).ok

    account = account_of(session, aw.alice)
    assert (account.status, account.lock_reason, account.locked_until) == ("active", None, None)
    assert account.failed_login_count == 0
    assert (
        account.password_hash,
        account.password_changed_at,
        account.must_change_password,
    ) == kept
    (row,) = audits(session, "account.release_login_lock")
    assert (row.outcome, row.details["previous_lock_reason"]) == ("success", "failed_logins")
    assert audits(session) == []


def test_a_login_lock_too_is_only_for_the_admin_to_open(aw, owner_session, session, frozen_clock):
    lock_after_wrong_passwords(owner_session, frozen_clock, aw.alice)

    result = release(session, frozen_clock, aw.bob)

    assert (result.decision.outcome, result.decision.rule_ids) == ("denied", ("BR-04",))
    assert account_of(session, aw.alice).status == "locked"
    assert [row.outcome for row in audits(session, "account.release_login_lock")] == ["denied"]


def test_a_login_lock_can_be_opened_with_a_new_password(aw, owner_session, session, frozen_clock):
    lock_after_wrong_passwords(owner_session, frozen_clock, aw.alice)
    add_phone(owner_session, aw.alice, secret="s", registered_at=frozen_clock.now())
    owner_session.commit()

    assert release(session, frozen_clock, aw.world.carol, reset=True).ok

    assert account_of(session, aw.alice).must_change_password is True
    assert len(messages(session)) == 1


def test_with_a_reset_only_the_registered_device_learns_the_new_password(
    aw, owner_session, session, frozen_clock
):
    add_phone(owner_session, aw.alice, secret="s", registered_at=frozen_clock.now())
    owner_session.commit()
    before = account_of(session, aw.alice).password_hash

    result = release(session, frozen_clock, aw.world.carol, reset=True)

    account = account_of(session, aw.alice)
    assert (account.status, account.must_change_password) == ("active", True)
    assert account.password_hash != before
    assert account.password_changed_at == frozen_clock.now()
    (body,) = messages(session)
    temporary = body.removeprefix(accounts.TEMP_PASSWORD_PREFIX).split("\n")[0]
    assert verify_password(account.password_hash, temporary)
    (row,) = audits(session)
    assert row.details["credential_reset"] is True
    assert temporary not in f"{result.data}{row.details}"
    since = frozen_clock.now() - timedelta(days=1)
    assert SqlStateView(session).self_service_successes(aw.alice.id, since) == 0


def test_a_reset_without_a_registered_device_changes_nothing(aw, session, frozen_clock):
    with pytest.raises(DomainError) as error:
        release(session, frozen_clock, aw.world.carol, reset=True)

    assert error.value.code == "no_registered_device"
    assert account_of(session, aw.alice).lock_reason == "security_hold"
    assert audits(session) == []


def test_the_list_says_who_can_receive_a_temporary_password(
    aw, owner_session, session, frozen_clock
):
    give_account(owner_session, aw.bob, status="locked", lock_reason="security_hold")
    add_phone(owner_session, aw.bob, secret="s", registered_at=frozen_clock.now())
    owner_session.commit()

    rows, _ = accounts.list_locked_accounts(session, portal_ctx(aw.world.carol), clock=frozen_clock)

    assert {row["employee_code"]: row["has_device"] for row in rows} == {
        "NV0001": False,
        "NV0002": True,
    }
