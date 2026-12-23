"""What Agent 67 says to an external ticket system, in terms that belong to no vendor
(INTEGRATION_SRS 3, INTEGRATION TH-02). An adapter in ``helpdesk.integrations`` implements
``TicketSink``; the services only know this module.

``OutboundTicket`` and ``OutboundNote`` are the whole of what may leave the system (SRS 3.5):
adding a field here sends more data outside. Error messages hold no secret and no ticket text.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from helpdesk.core.errors import DomainError

# Values of the fields of one ticket as the external system stores them. The keys are the same
# for every adapter; ``reference`` is our ticket number and ``title`` the subject.
ExternalFields = dict[str, str | int]

REFERENCE_FIELD = "reference"
TITLE_FIELD = "title"
STATUS_FIELD = "status"


@dataclass(frozen=True)
class Requester:
    code: str
    full_name: str
    username: str | None


@dataclass(frozen=True)
class OutboundTicket:
    """``type``, ``category``, ``subcategory``, ``priority``, ``status`` and ``verification`` are
    the values of our own enums."""

    reference: str
    subject: str
    description: str
    ai_summary: str | None
    type: str
    category: str
    subcategory: str
    priority: str
    status: str
    requester: Requester | None
    verification: str


class NoteKind(StrEnum):
    """Why IT of the external system is told something. A closed list: no free text leaves."""

    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED_BY_REQUESTER = "cancelled_by_requester"
    CANCELLED_AS_DUPLICATE = "cancelled_as_duplicate"
    CANCELLED_BY_IT = "cancelled_by_it"
    CANCELLED_BY_SYSTEM = "cancelled_by_system"


@dataclass(frozen=True)
class OutboundNote:
    """An internal comment. ``reference`` and ``event_id`` identify it for good, so that an
    adapter can find it again before sending it a second time (FR-INT-10)."""

    reference: str
    event_id: int
    kind: NoteKind


@dataclass(frozen=True)
class RenderedTicket:
    """``closes`` means the ``status`` field ends the ticket for good over there: nothing can be
    added or changed afterwards, so it is sent last."""

    fields: ExternalFields
    closes: bool


@dataclass(frozen=True)
class ExternalTicket:
    id: str
    fields: ExternalFields
    requester_ids: frozenset[str]
    is_deleted: bool
    is_closed: bool


class CheckOutcome(StrEnum):
    OK = "ok"
    FAILED = "failed"
    WARNING = "warning"
    UNVERIFIED = "unverified"


@dataclass(frozen=True)
class CheckResult:
    item: str
    outcome: CheckOutcome
    detail: str | None = None


class SinkError(DomainError):
    def __init__(self, message: str) -> None:
        super().__init__(type(self).code_name, message)

    code_name = "sink_error"


class TemporarySinkError(SinkError):
    """The same call may work later: a timeout or a server error."""

    code_name = "sink_temporary"


class UnreachableSinkError(TemporarySinkError):
    """Nothing can be sent at all, so no single ticket is to blame."""

    code_name = "sink_unreachable"


class SinkDataError(SinkError):
    """This request is refused or cannot be confirmed; sending it again does not help."""

    code_name = "sink_data"


class TicketSink(Protocol):
    """Where tickets are copied to. Every method may raise ``SinkError``; the calls that write
    are ``create``, ``update``, ``add_requester`` and ``add_note``."""

    def begin_cycle(self) -> None:
        """Forget what was looked up before and confirm that the system answers."""
        ...

    def render(self, ticket: OutboundTicket) -> RenderedTicket: ...

    def find_by_reference(self, reference: str) -> list[ExternalTicket]:
        """Every ticket that carries this reference, deleted ones included."""
        ...

    def read(self, ticket_id: str) -> ExternalTicket | None: ...

    def create(self, fields: ExternalFields) -> str:
        """Returns the id of the new ticket."""
        ...

    def update(self, ticket_id: str, fields: ExternalFields) -> None: ...

    def find_person(self, requester: Requester) -> str | None:
        """The id of the one user who is certainly this person, else None."""
        ...

    def add_requester(self, ticket_id: str, person_id: str) -> None: ...

    def find_note(self, ticket_id: str, note: OutboundNote) -> str | None:
        """The id of the comment already made for this note."""
        ...

    def add_note(self, ticket_id: str, note: OutboundNote) -> str:
        """Returns the id of the new comment."""
        ...
