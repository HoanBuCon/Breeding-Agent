"""reset_password (SV-01): who may do it, what changes, and that the password stays off record."""

import pytest
from company_rows import START, add_conversation, build_world
from identity_rows import add_device, context_of, phone_messages, phone_temp_password, stored_text
from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.errors import DomainError
from helpdesk.core.security import verify_password
from helpdesk.models.audit import AuditLog
from helpdesk.models.itsm import Ticket
from helpdesk.models.org import Account
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.identity import accounts


def reset(session: Session, clock, rng, conversation_id: int):
    return accounts.reset_password(
        session,
        context_of(session, conversation_id),
        policy=PolicyEngine(clock),
        clock=clock,
        rng=rng,
    )


def account_of(session: Session, account: Account) -> Account:
    session.expire_all()
    return session.get_one(Account, account.id)


def test_reset_sets_a_temporary_password_and_lifts_a_failed_login_lock(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session, verified=world.alice)

    result = reset(session, frozen_clock, seeded_rng, conv.id)

    assert result.ok
    assert result.data.pop("ticket_number").startswith("REQ-")
    assert result.data == {
        "account_status": "active",
        "change_required_at_login": True,
        "delivered_to": "phone",
    }
    account = account_of(session, world.alice_account)
    password = phone_temp_password(session, device.id)
    assert verify_password(account.password_hash, password)
    assert (account.must_change_password, account.password_changed_at) == (True, START)
    assert (account.status, account.lock_reason, account.failed_login_count) == ("active", None, 0)
    body = phone_messages(session, device.id, "temp_password")[0].body
    assert body is not None
    assert "IT không bao giờ hỏi mật khẩu này qua chat hay điện thoại" in body


def test_temporary_password_is_long_and_free_of_look_alike_characters(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session, verified=world.alice)

    reset(session, frozen_clock, seeded_rng, conv.id)

    password = phone_temp_password(session, device.id)
    assert len(password) == accounts.TEMP_PASSWORD_LENGTH
    assert not set(password) & set("0O1lIo")


def test_the_password_is_nowhere_but_the_phone_and_its_hash(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session, verified=world.alice)

    result = reset(session, frozen_clock, seeded_rng, conv.id)

    password = phone_temp_password(session, device.id)
    assert password not in repr(result) + stored_text(session)
    (entry,) = session.scalars(select(AuditLog)).all()
    assert (entry.action, entry.outcome) == ("account.reset_password", "success")
    assert entry.details["unlocked"] is True
    assert entry.details["previous_lock_reason"] == "failed_logins"


def test_reset_of_an_active_account_does_not_touch_the_lock_fields(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session, locked=False)
    add_device(owner_session, world.alice)
    conv = add_conversation(owner_session, verified=world.alice)

    result = reset(session, frozen_clock, seeded_rng, conv.id)

    assert result.ok
    assert account_of(session, world.alice_account).status == "active"
    assert session.scalars(select(AuditLog)).one().details["unlocked"] is False


def test_unverified_caller_is_refused_and_nothing_changes(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    device = add_device(owner_session, world.alice)
    conv = add_conversation(owner_session, claimed=world.alice)

    result = reset(session, frozen_clock, seeded_rng, conv.id)

    assert result.decision.outcome == "needs_verification"
    assert account_of(session, world.alice_account).password_hash == "x"
    assert phone_messages(session, device.id, "temp_password") == []
    assert session.scalars(select(AuditLog)).one().outcome == "denied"


def test_security_hold_is_refused(owner_session, session, frozen_clock, seeded_rng):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    world.alice_account.lock_reason = "security_hold"
    owner_session.commit()
    conv = add_conversation(owner_session, verified=world.alice)

    result = reset(session, frozen_clock, seeded_rng, conv.id)

    assert (result.decision.outcome, result.decision.rule_ids) == ("denied", ("BR-04",))
    assert account_of(session, world.alice_account).password_hash == "x"


def test_privileged_account_is_refused(owner_session, session, frozen_clock, seeded_rng):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    world.alice_account.is_privileged = True
    owner_session.commit()
    conv = add_conversation(owner_session, verified=world.alice)

    assert reset(session, frozen_clock, seeded_rng, conv.id).decision.rule_ids == ("BR-05",)


def test_fourth_self_service_action_in_a_day_is_refused(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session, locked=False)
    add_device(owner_session, world.alice)
    conv = add_conversation(owner_session, verified=world.alice)

    results = [reset(session, frozen_clock, seeded_rng, conv.id) for _ in range(4)]

    assert [r.ok for r in results] == [True, True, True, False]
    assert results[3].decision.reason == "daily_self_service_limit"


def test_no_registered_device_fails_before_anything_is_written(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    add_device(owner_session, world.alice, active=False)
    conv = add_conversation(owner_session, verified=world.alice)

    with pytest.raises(DomainError) as error:
        reset(session, frozen_clock, seeded_rng, conv.id)

    assert error.value.code == "no_registered_device"
    account = account_of(session, world.alice_account)
    assert (account.password_hash, account.status, account.must_change_password) == (
        "x",
        "locked",
        False,
    )
    assert session.scalars(select(AuditLog)).all() == []


@pytest.mark.parametrize("status", ["disabled", "not_provisioned"])
def test_accounts_that_cannot_log_in_are_not_reset(
    owner_session, session, frozen_clock, seeded_rng, status
):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    world.alice_account.status = status
    world.alice_account.lock_reason = None
    owner_session.commit()
    conv = add_conversation(owner_session, verified=world.alice)

    with pytest.raises(DomainError) as error:
        reset(session, frozen_clock, seeded_rng, conv.id)

    assert error.value.code == f"account_{status}"


def test_reset_files_a_resolved_ticket_in_the_same_transaction(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    conv = add_conversation(owner_session, verified=world.alice)

    result = reset(session, frozen_clock, seeded_rng, conv.id)

    ticket = session.scalars(select(Ticket)).one()
    assert result.data["ticket_number"] == ticket.number
    assert (ticket.status, ticket.type, ticket.service_code) == (
        "resolved",
        "service_request",
        "SV-01",
    )
    assert (ticket.category, ticket.subcategory, ticket.requester_id) == (
        "account",
        "password",
        world.alice.id,
    )
    assert (ticket.requester_verification, ticket.conversation_id) == ("otp", conv.id)
    entry = session.scalars(select(AuditLog)).one()
    assert (entry.ticket_id, entry.details["ticket_number"]) == (ticket.id, ticket.number)


def test_refused_reset_files_no_ticket(owner_session, session, frozen_clock, seeded_rng):
    world = build_world(owner_session)
    add_device(owner_session, world.alice)
    conv = add_conversation(owner_session, claimed=world.alice)

    reset(session, frozen_clock, seeded_rng, conv.id)

    assert session.scalars(select(Ticket)).all() == []


def test_reset_that_fails_for_a_missing_device_files_no_ticket(
    owner_session, session, frozen_clock, seeded_rng
):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, verified=world.alice)

    with pytest.raises(DomainError):
        reset(session, frozen_clock, seeded_rng, conv.id)

    assert session.scalars(select(Ticket)).all() == []


def test_unlock_files_a_resolved_ticket_with_its_number_in_the_result(
    owner_session, session, frozen_clock
):
    world = build_world(owner_session)
    conv = add_conversation(owner_session, verified=world.alice)

    result = accounts.unlock_account(
        session, context_of(session, conv.id), policy=PolicyEngine(frozen_clock), clock=frozen_clock
    )

    ticket = session.scalars(select(Ticket)).one()
    assert result.data["ticket_number"] == ticket.number
    assert (ticket.status, ticket.service_code, ticket.subcategory) == (
        "resolved",
        "SV-02",
        "lockout",
    )
    assert session.scalars(select(AuditLog)).one().ticket_id == ticket.id
