"""Tickets in the states the ticket sync cares about, committed for real."""

from dataclasses import dataclass

from access_rows import add_person
from company_rows import START, World, add_conversation, build_world
from sqlalchemy import select
from sqlalchemy.orm import Session
from ticket_rows import incident_draft, logged_in_ctx

from helpdesk.core.clock import FrozenClock
from helpdesk.models.enums import TicketStatus
from helpdesk.models.integration import TicketSync
from helpdesk.models.itsm import Ticket
from helpdesk.policy.context import ActionContext
from helpdesk.services.tickets import filing, transitions


@dataclass
class SyncWorld:
    company: World
    clock: FrozenClock
    conversation_id: int
    person_code: str


def build_sync_world(session: Session) -> SyncWorld:
    company = build_world(session)
    add_person(session, "NV0004", company.kt)
    conversation = add_conversation(session, authenticated=company.alice)
    session.commit()
    return SyncWorld(company, FrozenClock(START), conversation.id, company.alice.code)


def requester_ctx(world: SyncWorld) -> ActionContext:
    return logged_in_ctx(world.company.alice.id, world.conversation_id)


def file_ticket(
    session: Session,
    world: SyncWorld,
    status: TicketStatus = TicketStatus.NEW,
    *,
    ctx: ActionContext | None = None,
    **draft: object,
) -> Ticket:
    """A ticket of Alice; ``status`` is one a ticket can start in."""
    values = {"service_code": None, **draft}
    ticket, _ = filing.open_ticket(
        session,
        ctx or requester_ctx(world),
        incident_draft(**values),
        clock=world.clock,
        status=status,
    )
    session.commit()
    return ticket


def move(
    session: Session,
    world: SyncWorld,
    ticket: Ticket,
    *path: TicketStatus,
    ctx: ActionContext | None = None,
) -> None:
    for status in path:
        transitions.change_status(
            session, ctx or requester_ctx(world), ticket, status, clock=world.clock
        )
    session.commit()


def sync_of(session: Session, ticket: Ticket) -> TicketSync:
    session.rollback()  # the worker committed from other sessions
    return session.scalars(
        select(TicketSync)
        .where(TicketSync.ticket_id == ticket.id)
        .execution_options(populate_existing=True)
    ).one()
