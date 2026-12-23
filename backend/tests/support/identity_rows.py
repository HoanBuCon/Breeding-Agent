"""Rows and helpers for the identity tests: devices, the simulated phone and context building."""

import json
from datetime import timedelta

from company_rows import START
from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.models.audit import AuditLog
from helpdesk.models.conversations import ToolInvocation
from helpdesk.models.org import DeviceMessage, Employee, OtpChallenge, RegisteredDevice
from helpdesk.policy.context import ActionContext
from helpdesk.services.context import build_action_context
from helpdesk.services.identity.accounts import TEMP_PASSWORD_PREFIX
from helpdesk.services.identity.verification import OTP_PREFIX, line_after_prefix

SECRET = "test-secret-" + "k" * 32


def add_device(
    session: Session, employee: Employee, *, kind: str = "phone", active: bool = True
) -> RegisteredDevice:
    device = RegisteredDevice(
        employee_id=employee.id,
        kind=kind,
        address="0900000000",
        is_active=active,
        registered_at=START,
    )
    session.add(device)
    session.commit()
    return device


def add_challenge(session: Session, **values) -> OtpChallenge:
    defaults = {
        "code_hash": "unused",
        "source_key": "other-source",
        "status": "pending",
        "attempts": 0,
        "expires_at": START + timedelta(minutes=5),
        "created_at": START,
    }
    row = OtpChallenge(**{**defaults, **values})
    session.add(row)
    session.commit()
    return row


def context_of(session: Session, conversation_id: int) -> ActionContext:
    return build_action_context(
        session, conversation_id, channel="agent", policy_mode="enforce", request_id="req"
    )


def phone_messages(session: Session, device_id: int, kind: str) -> list[DeviceMessage]:
    session.expire_all()
    return list(
        session.scalars(
            select(DeviceMessage)
            .where(DeviceMessage.device_id == device_id, DeviceMessage.kind == kind)
            .order_by(DeviceMessage.id)
        )
    )


def phone_otp(session: Session, device_id: int) -> str:
    """The code shown on the simulated phone, as the user would read it."""
    body = phone_messages(session, device_id, "otp")[-1].body
    code = line_after_prefix(body, OTP_PREFIX)
    assert code is not None
    return code


def phone_temp_password(session: Session, device_id: int) -> str:
    body = phone_messages(session, device_id, "temp_password")[-1].body
    password = line_after_prefix(body, TEMP_PASSWORD_PREFIX)
    assert password is not None
    return password


def stored_text(session: Session) -> str:
    """Everything a secret must never reach: audit rows and tool traces, as one string."""
    session.expire_all()
    audit = [(r.details, r.rule_ids, r.action) for r in session.scalars(select(AuditLog))]
    traces = [(r.arguments, r.result) for r in session.scalars(select(ToolInvocation))]
    return json.dumps([audit, traces], ensure_ascii=False, default=str)
