"""Which systems hold the tickets and the accounts of this database (FR-PLT-03), what has been
exchanged with the external ticket system (FR-INT-01, 05) and how the jobs of the worker went."""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Index,
    Integer,
    SmallInteger,
    UniqueConstraint,
    event,
    func,
    insert,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from helpdesk.core.model_base import (
    IdMixin,
    empty_json_object,
    false_default,
    fk,
    one_of,
    zero_default,
)
from helpdesk.models.base import Base
from helpdesk.models.enums import (
    ExternalOperationKind,
    ExternalOperationState,
    IdentityProvider,
    SyncConflictKind,
    SyncState,
    TicketDesk,
)

INTEGRATION_STATE_ID = 1


class IntegrationState(Base):
    """Exactly one row, present from the moment the table exists. The application only reads it."""

    __tablename__ = "integration_state"
    __table_args__ = (
        CheckConstraint(f"id = {INTEGRATION_STATE_ID}", name="single_row"),
        one_of("ticket_desk", TicketDesk),
        one_of("identity_provider", IdentityProvider),
    )

    id: Mapped[int] = mapped_column(
        SmallInteger,
        primary_key=True,
        autoincrement=False,
        server_default=text(str(INTEGRATION_STATE_ID)),
    )
    ticket_desk: Mapped[str] = mapped_column(server_default=text(f"'{TicketDesk.CORE}'"))
    identity_provider: Mapped[str] = mapped_column(
        server_default=text(f"'{IdentityProvider.SIMULATED}'")
    )
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # Written by reset-db; Agent 67 holds the same value when its data belongs to this database
    data_code: Mapped[str | None]


@event.listens_for(IntegrationState.__table__, "after_create")
def _insert_default_row(table, connection, **_kwargs) -> None:
    connection.execute(insert(table))


class ExternalOperation(IdMixin, Base):
    """A change of an external system that the rules allowed (FR-EXE-02). Never holds a
    password."""

    __tablename__ = "external_operations"
    __table_args__ = (
        one_of("kind", ExternalOperationKind),
        one_of("state", ExternalOperationState),
        UniqueConstraint("tool_invocation_id"),
        UniqueConstraint("approval_id"),
        CheckConstraint("attempts >= 0", name="attempts_non_negative"),
        # One pending change of a kind for one person and target (FR-EXE-04).
        Index(
            "uq_external_operations_pending",
            "kind",
            "employee_id",
            "target_code",
            unique=True,
            postgresql_where=text(f"state = '{ExternalOperationState.PENDING}'"),
        ),
    )

    kind: Mapped[str]
    employee_id: Mapped[int] = fk("employees.id")
    account_id: Mapped[int] = fk("accounts.id")
    # What is changed besides the account (a resource code), else empty
    target_code: Mapped[str] = mapped_column(server_default=text("''"))
    params: Mapped[Any] = mapped_column(JSONB, server_default=empty_json_object())
    # The ``ActionContext`` and ``Decision`` that authorised the change
    context: Mapped[Any] = mapped_column(JSONB)
    decision: Mapped[Any] = mapped_column(JSONB)
    state: Mapped[str] = mapped_column(server_default=text(f"'{ExternalOperationState.PENDING}'"))
    attempts: Mapped[int] = mapped_column(Integer, server_default=zero_default())
    # While pending: whoever acts on it holds it until this moment
    next_attempt_at: Mapped[datetime]
    last_error: Mapped[str | None]
    # A command that changes the account may have reached the external system
    command_sent: Mapped[bool] = mapped_column(server_default=false_default())
    tool_invocation_id: Mapped[int | None] = fk("tool_invocations.id", nullable=True)
    approval_id: Mapped[int | None] = fk("approval_requests.id", nullable=True)
    created_at: Mapped[datetime]
    finished_at: Mapped[datetime | None]


class TicketSync(IdMixin, Base):
    """One row per ticket that was ever due for the external system."""

    __tablename__ = "ticket_sync"
    __table_args__ = (
        UniqueConstraint("ticket_id"),
        UniqueConstraint("external_id"),
        one_of("state", SyncState),
        CheckConstraint("attempts >= 0", name="attempts_non_negative"),
    )

    ticket_id: Mapped[int] = fk("tickets.id")
    external_id: Mapped[str | None]
    state: Mapped[str] = mapped_column(server_default=text(f"'{SyncState.PENDING}'"))
    # The fields as built here the last time both sides agreed on them
    snapshot: Mapped[Any] = mapped_column(JSONB, server_default=empty_json_object())
    last_event_id: Mapped[int] = mapped_column(BigInteger, server_default=zero_default())
    requester_attached: Mapped[bool] = mapped_column(server_default=false_default())
    requester_check_at: Mapped[datetime | None]
    attempts: Mapped[int] = mapped_column(Integer, server_default=zero_default())
    next_attempt_at: Mapped[datetime | None]
    last_error: Mapped[str | None]
    synced_at: Mapped[datetime | None]
    # What the other side held when last looked at, in our terms
    seen: Mapped[Any] = mapped_column(JSONB, server_default=empty_json_object())
    external_url: Mapped[str | None]
    # None: read the ticket again in the next cycle, whether it shows as changed or not
    checked_at: Mapped[datetime | None]
    pull_error: Mapped[str | None]


class TicketSyncConflict(IdMixin, Base):
    """What an IT admin may want to look at again. Rows are never changed."""

    __tablename__ = "ticket_sync_conflicts"
    __table_args__ = (one_of("kind", SyncConflictKind),)

    ticket_id: Mapped[int] = fk("tickets.id")
    kind: Mapped[str]
    core_value: Mapped[str | None]
    external_value: Mapped[str | None]
    created_at: Mapped[datetime]


class TicketCommentSync(IdMixin, Base):
    """Which external comment stands for which event of a ticket, unique both ways."""

    __tablename__ = "ticket_comment_sync"
    __table_args__ = (UniqueConstraint("event_id"), UniqueConstraint("external_comment_id"))

    ticket_id: Mapped[int] = fk("tickets.id")
    event_id: Mapped[int] = fk("ticket_events.id")
    external_comment_id: Mapped[str]
    created_at: Mapped[datetime]


class WorkerJobState(IdMixin, Base):
    """The last run of each job of the worker."""

    __tablename__ = "worker_job_state"

    name: Mapped[str] = mapped_column(unique=True)
    started_at: Mapped[datetime]
    finished_at: Mapped[datetime | None]
    error: Mapped[str | None]
    # The time of the newest external change read in full, by the clock of the other side
    cursor: Mapped[datetime | None]
