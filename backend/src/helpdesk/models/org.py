"""Organisation and identity (ERD 2.1)."""

from datetime import date, datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from helpdesk.contract.enums import EmployeeRole
from helpdesk.core.model_base import IdMixin, false_default, fk, one_of, zero_default
from helpdesk.models.base import Base
from helpdesk.models.enums import (
    AccountStatus,
    DeviceKind,
    DeviceMessageKind,
    EmploymentStatus,
    LockReason,
    OtpStatus,
)


class Department(IdMixin, Base):
    __tablename__ = "departments"

    code: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    # Circular with employees.department_id: created by ALTER TABLE after both tables exist.
    head_employee_id: Mapped[int | None] = mapped_column(
        ForeignKey("employees.id", use_alter=True), nullable=True
    )


class Employee(IdMixin, Base):
    __tablename__ = "employees"
    __table_args__ = (
        one_of("role", EmployeeRole),
        one_of("employment_status", EmploymentStatus),
    )

    code: Mapped[str] = mapped_column(unique=True)
    full_name: Mapped[str]
    email: Mapped[str]
    department_id: Mapped[int] = fk("departments.id")
    title: Mapped[str]
    # Functional rights only; approval rights come from departments.head_employee_id (ERD 2.1).
    role: Mapped[str]
    manager_id: Mapped[int | None] = fk("employees.id", nullable=True)
    employment_status: Mapped[str]
    start_date: Mapped[date | None]
    end_date: Mapped[date | None]
    phone_public: Mapped[str | None]


class Account(IdMixin, Base):
    __tablename__ = "accounts"
    __table_args__ = (
        one_of("status", AccountStatus),
        one_of("lock_reason", LockReason),
        UniqueConstraint("employee_id", name="uq_accounts_employee_id"),
    )

    employee_id: Mapped[int] = fk("employees.id")
    username: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str | None]  # NULL = no password yet (not_provisioned): cannot log in
    status: Mapped[str]
    lock_reason: Mapped[str | None]
    must_change_password: Mapped[bool] = mapped_column(server_default=false_default())
    failed_login_count: Mapped[int] = mapped_column(Integer, server_default=zero_default())
    locked_until: Mapped[datetime | None]
    is_privileged: Mapped[bool] = mapped_column(server_default=false_default())
    password_changed_at: Mapped[datetime | None]
    disabled_at: Mapped[datetime | None]
    # The account at the external system this one is tied to, from its first sign-in (FR-IDP-08)
    external_subject: Mapped[str | None] = mapped_column(unique=True)


class RegisteredDevice(IdMixin, Base):
    __tablename__ = "registered_devices"
    __table_args__ = (
        one_of("kind", DeviceKind),
        # At most one active device per employee (ERD invariant 1)
        Index(
            "uq_registered_devices_active_employee",
            "employee_id",
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )

    employee_id: Mapped[int] = fk("employees.id")
    kind: Mapped[str]
    address: Mapped[str]
    phone_token_hash: Mapped[str | None]
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))
    registered_at: Mapped[datetime]


class DeviceMessage(IdMixin, Base):
    __tablename__ = "device_messages"
    __table_args__ = (one_of("kind", DeviceMessageKind),)

    device_id: Mapped[int] = fk("registered_devices.id")
    kind: Mapped[str]
    # Deliberate exception to the "no OTP at rest" rule: this simulates the user's own phone.
    body: Mapped[str | None]
    created_at: Mapped[datetime]
    read_at: Mapped[datetime | None]


class OtpChallenge(IdMixin, Base):
    __tablename__ = "otp_challenges"
    __table_args__ = (
        one_of("status", OtpStatus),
        CheckConstraint("attempts >= 0", name="attempts_non_negative"),
        Index("ix_otp_challenges_employee_created", "employee_id", "created_at"),
        Index("ix_otp_challenges_source_created", "source_key", "created_at"),
        Index("ix_otp_challenges_conversation", "conversation_id"),
    )

    # Approved deviation from the ERD: NULL marks a decoy challenge, created when someone claims
    # an employee code that does not exist or has no device. It still consumes the source quota
    # and keeps responses uniform (BR-02), without revealing which codes exist.
    employee_id: Mapped[int | None] = fk("employees.id", nullable=True)
    conversation_id: Mapped[int] = fk("conversations.id")
    # HMAC-SHA256 keyed with the server secret; a plain hash of 6 digits is brute-forceable.
    code_hash: Mapped[str]
    source_key: Mapped[str]
    initiated_by_owner: Mapped[bool] = mapped_column(server_default=false_default())
    status: Mapped[str] = mapped_column(server_default=text("'pending'"))
    attempts: Mapped[int] = mapped_column(Integer, server_default=zero_default())
    expires_at: Mapped[datetime]
    verified_at: Mapped[datetime | None]
    created_at: Mapped[datetime]
