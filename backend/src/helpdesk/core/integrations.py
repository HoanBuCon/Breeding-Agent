"""What Agent 67 says to an external ticket system, in terms that belong to no vendor
(INTEGRATION_SRS 3, INTEGRATION TH-02). An adapter in ``helpdesk.integrations`` implements
``TicketSink``; the services only know this module.

``OutboundTicket`` and ``OutboundNote`` are the whole of what may leave the system (SRS 3.5):
adding a field here sends more data outside. What comes back is untrusted: an adapter returns
plain text and never an internal comment. Error messages hold no secret and no ticket text.
"""

from dataclasses import dataclass
from datetime import datetime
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


class RemoteStatus(StrEnum):
    """Where a ticket stands over there, whatever the vendor calls it."""

    NEW = "new"
    WORKING = "working"
    WAITING = "waiting"
    SOLVED = "solved"
    CLOSED = "closed"


@dataclass(frozen=True)
class RemoteValues:
    """``priority`` is one of our priorities. None means the value has no meaning here."""

    status: RemoteStatus | None
    priority: str | None


@dataclass(frozen=True)
class Assignee:
    id: str
    name: str


@dataclass(frozen=True)
class ExternalAccount:
    """An active user of the external system."""

    username: str
    registration_code: str | None


class NoteKind(StrEnum):
    """What IT of the external system is told. A closed list: the only free text that leaves is
    the requester's reply."""

    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED_BY_REQUESTER = "cancelled_by_requester"
    CANCELLED_AS_DUPLICATE = "cancelled_as_duplicate"
    CANCELLED_BY_IT = "cancelled_by_it"
    CANCELLED_BY_SYSTEM = "cancelled_by_system"
    REQUESTER_REPLY = "requester_reply"


@dataclass(frozen=True)
class OutboundNote:
    """A comment: internal, except the requester's reply, which carries ``text``. ``reference``
    and ``event_id`` identify it for good, so that an adapter can find it again before sending it
    a second time (FR-INT-10)."""

    reference: str
    event_id: int
    kind: NoteKind
    text: str | None = None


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
    status: RemoteStatus | None
    priority: str | None
    assignees: tuple[Assignee, ...]
    modified_at: datetime
    solved_at: datetime | None


@dataclass(frozen=True)
class Changes:
    """Tickets changed since a moment, oldest change first. ``unreadable`` are the ids of those
    the adapter could not make sense of."""

    tickets: tuple[ExternalTicket, ...]
    unreadable: tuple[str, ...] = ()


@dataclass(frozen=True)
class ExternalComment:
    """A public comment or solution. ``own_mark`` is ``(reference, event id)`` when this system
    wrote it itself."""

    id: str
    author_name: str
    text: str
    written_at: datetime
    own_mark: tuple[str, int] | None = None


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

    def mapped(self, status: str, priority: str) -> ExternalFields:
        """The status and priority fields that stand for ours. Calls nothing."""
        ...

    def meaning(self, fields: ExternalFields) -> RemoteValues:
        """What the status and priority in ``fields`` mean; absent ones are None. Calls
        nothing."""
        ...

    def changes_since(self, moment: datetime | None) -> Changes:
        """Every ticket modified at ``moment`` or later, or every ticket when it is None."""
        ...

    def public_comments(self, ticket_id: str) -> list[ExternalComment]:
        """Oldest first. Internal comments are never returned."""
        ...

    def account_of(self, person_id: str) -> ExternalAccount | None: ...

    def web_url(self, ticket_id: str) -> str:
        """Where a person opens the ticket. Calls nothing."""
        ...
