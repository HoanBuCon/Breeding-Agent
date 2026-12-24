"""BR-17: an IT admin replaces the registered device from the ticket of the person (URD 3.6)."""

import threading

import pytest
from access_rows import conversation_for, portal_ctx
from company_rows import START
from people_rows import build_people_world
from sqlalchemy import select
from sqlalchemy.orm import Session
from ticket_rows import events_of, incident_draft

from helpdesk.core.errors import DomainError, InvalidInputError
from helpdesk.core.rng import SeededRng
from helpdesk.models.audit import AuditLog
from helpdesk.models.enums import DeviceVerification, TicketCategory
from helpdesk.models.org import DeviceMessage, OtpChallenge, RegisteredDevice
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.desk import otp_device
from helpdesk.services.identity import verification
from helpdesk.services.tickets import filing

SECRET = "test-secret"
OLD_NUMBER = "+84 900 000 001"
NEW_NUMBER = "+84 912 345 678"


@pytest.fixture
def pw(owner_session, frozen_clock):
    world = build_people_world(owner_session)
    owner_session.add(
        RegisteredDevice(
            employee_id=world.alice.id,
            kind="phone",
            address=OLD_NUMBER,
            is_active=True,
            registered_at=START,
        )
    )
    owner_session.commit()
    return world


@pytest.fixture
def ticket(pw, owner_session, frozen_clock):
    def file(who, **draft):
        values = {"category": TicketCategory.ACCOUNT, "subcategory": "mfa_device", **draft}
        conversation = conversation_for(owner_session, who, public_id=f"c-{who.code}")
        ctx = ActionContext(
            channel="agent",
            conversation_id=conversation.id,
            authenticated_employee_id=who.id,
            identity_level="authenticated",
        )
        row, _ = filing.open_ticket(
            owner_session, ctx, incident_draft(**values), clock=frozen_clock
        )
        owner_session.commit()
        return row

    return file


def ask_for_code(app_engine, who, clock, conversation_id):
    ctx = ActionContext(
        channel="agent",
        conversation_id=conversation_id,
        authenticated_employee_id=who.id,
        identity_level="authenticated",
        source_key="source-1",
    )
    with Session(app_engine) as session, session.begin():
        assert verification.start_verification(
            session,
            ctx,
            employee_code=None,
            policy=PolicyEngine(clock),
            clock=clock,
            rng=SeededRng(1),
            secret=SECRET,
        ).ok


def change(session, clock, who, number, *, phone_number=NEW_NUMBER, note="Đã gọi máy lẻ 214"):
    return otp_device.change_otp_device(
        session,
        portal_ctx(who),
        number,
        phone_number,
        DeviceVerification.CALL_BACK_EXTENSION,
        note,
        policy=PolicyEngine(clock),
        clock=clock,
        secret=SECRET,
    )


def devices(session, who) -> list[tuple[str, bool]]:
    session.expire_all()
    query = select(RegisteredDevice).where(RegisteredDevice.employee_id == who.id)
    return [(d.address, d.is_active) for d in session.scalars(query.order_by(RegisteredDevice.id))]


def test_the_new_phone_replaces_the_old_one_and_the_number_stays_out_of_records(
    pw, ticket, app_engine, owner_session, frozen_clock
):
    row = ticket(pw.alice)
    ask_for_code(app_engine, pw.alice, frozen_clock, row.conversation_id)

    with Session(app_engine) as session, session.begin():
        assert change(session, frozen_clock, pw.carol, row.number).ok

    assert devices(owner_session, pw.alice) == [(OLD_NUMBER, False), (NEW_NUMBER, True)]
    assert owner_session.scalars(select(OtpChallenge.status)).all() == ["expired"]
    old_messages = owner_session.scalars(select(DeviceMessage).order_by(DeviceMessage.id)).all()
    assert [(m.kind, m.body is None) for m in old_messages] == [("otp", True), ("notice", False)]
    assert NEW_NUMBER not in old_messages[-1].body
    (audit_row,) = owner_session.scalars(
        select(AuditLog).where(AuditLog.action == "identity.change_device")
    )
    assert audit_row.details["verification_method"] == "call_back_extension"
    recorded = str(audit_row.details) + str([e.payload for e in events_of(owner_session, row)])
    assert "912" not in recorded
    assert "900 000" not in recorded
    owner_session.refresh(row)
    assert row.status == "new"


def test_an_it_admin_cannot_change_their_own_and_the_attempt_is_audited(
    pw, ticket, app_engine, owner_session, frozen_clock
):
    row = ticket(pw.carol)

    with Session(app_engine) as session, session.begin():
        result = change(session, frozen_clock, pw.carol, row.number)

    assert result.decision.rule_ids == ("BR-17",)
    assert devices(owner_session, pw.carol) == []
    assert owner_session.scalars(
        select(AuditLog.outcome).where(AuditLog.action == "identity.change_device")
    ).all() == ["denied"]


@pytest.mark.parametrize(
    "draft, request_values, error, code",
    [
        ({"subcategory": "password"}, {}, DomainError, "not_a_device_ticket"),
        ({}, {"phone_number": "+84 900 000 302"}, DomainError, "phone_number_unavailable"),
        ({}, {"phone_number": OLD_NUMBER}, DomainError, "device_unchanged"),
        ({}, {"note": "Gọi 0912 345 678"}, InvalidInputError, "phone_number_in_note"),
    ],
    ids=["other-ticket", "number-in-use", "same-number", "number-in-note"],
)
def test_nothing_changes_for_a_request_that_does_not_hold(
    draft, request_values, error, code, pw, ticket, app_engine, owner_session, frozen_clock
):
    row = ticket(pw.alice, **draft)

    with pytest.raises(error) as raised, Session(app_engine) as session, session.begin():
        change(session, frozen_clock, pw.carol, row.number, **request_values)

    assert raised.value.code == code
    assert devices(owner_session, pw.alice) == [(OLD_NUMBER, True)]


def test_an_ended_ticket_no_longer_changes_the_device(
    pw, ticket, app_engine, owner_session, frozen_clock
):
    row = ticket(pw.alice)
    row.status = "cancelled"
    owner_session.commit()

    with pytest.raises(DomainError) as raised, Session(app_engine) as session, session.begin():
        change(session, frozen_clock, pw.carol, row.number)

    assert raised.value.code == "not_a_device_ticket"
    assert devices(owner_session, pw.alice) == [(OLD_NUMBER, True)]


def test_a_code_asked_for_during_the_change_goes_to_the_new_phone(
    pw, ticket, app_engine, owner_session, frozen_clock
):
    row = ticket(pw.alice)
    errors: list[BaseException] = []

    def ask() -> None:
        try:
            ask_for_code(app_engine, pw.alice, frozen_clock, row.conversation_id)
        except BaseException as error:  # reported in the test's thread
            errors.append(error)

    thread = threading.Thread(target=ask)
    with Session(app_engine) as session, session.begin():
        change(session, frozen_clock, pw.carol, row.number)
        thread.start()
        thread.join(timeout=2)
        assert thread.is_alive()  # waiting for the quota lock of the person
    thread.join(timeout=30)

    assert errors == []
    sent_to = owner_session.scalars(
        select(RegisteredDevice.address)
        .join(DeviceMessage, DeviceMessage.device_id == RegisteredDevice.id)
        .where(DeviceMessage.kind == "otp")
    ).all()
    assert sent_to == [NEW_NUMBER]
