"""Which systems hold the tickets and the accounts of this database (FR-PLT-03)."""

from datetime import datetime

from sqlalchemy import CheckConstraint, SmallInteger, event, func, insert, text
from sqlalchemy.orm import Mapped, mapped_column

from helpdesk.models.base import Base, one_of
from helpdesk.models.enums import IdentityProvider, TicketDesk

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


@event.listens_for(IntegrationState.__table__, "after_create")
def _insert_default_row(table, connection, **_kwargs) -> None:
    connection.execute(insert(table))
