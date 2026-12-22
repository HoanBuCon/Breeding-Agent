"""FR-ACC-03 / BR-04: only ``it_admin`` releases a ``security_hold``, on the portal."""

import pytest
from access_rows import build_access_world, portal_ctx
from api_support import give_account
from sqlalchemy import select

from helpdesk.core.errors import DomainError, ForbiddenError, NotFoundError
from helpdesk.models.audit import AuditLog
from helpdesk.models.org import Account
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import accounts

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


def release(session, clock, who, code="NV0001", note=NOTE):
    return accounts.release_security_hold(
        session, portal_ctx(who), code, note, policy=PolicyEngine(clock), clock=clock
    )


def audits(session):
    query = select(AuditLog).where(AuditLog.action == "account.release_security_hold")
    return list(session.scalars(query.order_by(AuditLog.id)))


def test_the_admin_releases_the_hold_and_the_password_is_kept(aw, session, frozen_clock):
    before = account_of(session, aw.alice).password_hash

    result = release(session, frozen_clock, aw.world.carol)

    assert result.ok
    account = account_of(session, aw.alice)
    assert (account.status, account.lock_reason, account.failed_login_count) == ("active", None, 0)
    assert (account.password_hash, account.must_change_password) == (before, True)
    (row,) = audits(session)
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
        {"status": "locked", "lock_reason": "failed_logins"},
        {"status": "disabled", "lock_reason": "security_hold"},
    ],
)
def test_only_a_security_hold_can_be_released(aw, owner_session, session, frozen_clock, state):
    give_account(owner_session, aw.alice, **state)
    owner_session.commit()

    with pytest.raises(DomainError) as error:
        release(session, frozen_clock, aw.world.carol)

    assert error.value.code == "account_not_on_security_hold"
    assert account_of(session, aw.alice).status == state["status"]


def test_a_second_release_is_an_error_not_a_second_audit(aw, session, frozen_clock):
    release(session, frozen_clock, aw.world.carol)

    with pytest.raises(DomainError) as error:
        release(session, frozen_clock, aw.world.carol)

    assert error.value.code == "account_not_on_security_hold"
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


def test_the_list_holds_only_security_holds_and_is_for_the_admin(
    aw, owner_session, session, frozen_clock
):
    give_account(owner_session, aw.bob, status="locked", lock_reason="failed_logins")
    owner_session.commit()

    rows, total = accounts.list_security_holds(session, portal_ctx(aw.world.carol))

    assert total == 1
    assert [row["employee_code"] for row in rows] == ["NV0001"]
    assert accounts.list_security_holds(session, portal_ctx(aw.world.carol), text="nv0002")[1] == 0
    with pytest.raises(ForbiddenError):
        accounts.list_security_holds(session, portal_ctx(aw.bob))
