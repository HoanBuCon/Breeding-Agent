"""An external ticket system in memory, with the habits of the real one that matter: a closed
ticket takes no change, and nothing stops two tickets with the same reference.

``hook(operation, key, phase)`` is called before and after every call, so that a test can make
the process die or the system fail at that point.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from helpdesk.core.integrations import (
    ExternalFields,
    ExternalTicket,
    OutboundNote,
    OutboundTicket,
    RenderedTicket,
    Requester,
    SinkDataError,
)

CLOSING_STATUSES = ("closed", "rejected", "cancelled")
WRITES = ("create", "update", "add_requester", "add_note")

Hook = Callable[[str, str, str], None]


@dataclass
class Stored:
    fields: ExternalFields
    requesters: set[str] = field(default_factory=set)
    deleted: bool = False
    notes: dict[str, OutboundNote] = field(default_factory=dict)

    @property
    def closed(self) -> bool:
        return self.fields["status"] in CLOSING_STATUSES


class FakeSink:
    def __init__(self) -> None:
        self.tickets: dict[str, Stored] = {}
        self.people: dict[str, str] = {}
        self.hook: Hook = lambda operation, key, phase: None
        # A filter the server does not understand: every ticket comes back.
        self.unfiltered = False
        # Fields the server recomputes by itself instead of storing what was sent.
        self.ignored_fields: set[str] = set()
        self.calls: list[tuple[str, str, ExternalFields]] = []
        self.sent: list[OutboundTicket] = []
        self._ids = 0

    def writes(self) -> list[tuple[str, str, ExternalFields]]:
        return [call for call in self.calls if call[0] in WRITES]

    def by_reference(self, reference: str) -> list[Stored]:
        return [t for t in self.tickets.values() if t.fields["reference"] == reference]

    def _call[T](
        self, operation: str, key: str, run: Callable[[], T], fields: ExternalFields | None = None
    ) -> T:
        self.hook(operation, key, "before")
        self.calls.append((operation, key, dict(fields or {})))
        result = run()
        self.hook(operation, key, "after")
        return result

    def _new_id(self) -> str:
        self._ids += 1
        return str(self._ids)

    def _external(self, ticket_id: str) -> ExternalTicket:
        stored = self.tickets[ticket_id]
        return ExternalTicket(
            ticket_id,
            dict(stored.fields),
            frozenset(stored.requesters),
            stored.deleted,
            stored.closed,
        )

    def _open(self, ticket_id: str) -> Stored:
        stored = self.tickets[ticket_id]
        if stored.closed:
            raise SinkDataError("closed tickets take no change")
        return stored

    def begin_cycle(self) -> None:
        self._call("begin_cycle", "", lambda: None)

    def render(self, ticket: OutboundTicket) -> RenderedTicket:
        self.sent.append(ticket)
        fields: ExternalFields = {
            "reference": ticket.reference,
            "title": ticket.subject,
            "body": ticket.description,
            "type": ticket.type,
            "priority": ticket.priority,
            "status": ticket.status,
        }
        return RenderedTicket(fields, closes=ticket.status in CLOSING_STATUSES)

    def find_by_reference(self, reference: str) -> list[ExternalTicket]:
        def run() -> list[ExternalTicket]:
            return [
                self._external(ticket_id)
                for ticket_id, t in self.tickets.items()
                if self.unfiltered or t.fields["reference"] == reference
            ]

        return self._call("find", reference, run)

    def read(self, ticket_id: str) -> ExternalTicket | None:
        def run() -> ExternalTicket | None:
            return self._external(ticket_id) if ticket_id in self.tickets else None

        return self._call("read", ticket_id, run)

    def create(self, fields: ExternalFields) -> str:
        def run() -> str:
            ticket_id = self._new_id()
            self.tickets[ticket_id] = Stored({"status": "new", **fields})
            return ticket_id

        return self._call("create", str(fields["reference"]), run, fields)

    def update(self, ticket_id: str, fields: ExternalFields) -> None:
        def run() -> None:
            self._open(ticket_id).fields.update(
                {k: v for k, v in fields.items() if k not in self.ignored_fields}
            )

        self._call("update", ticket_id, run, fields)

    def find_person(self, requester: Requester) -> str | None:
        return self._call("find_person", requester.code, lambda: self.people.get(requester.code))

    def add_requester(self, ticket_id: str, person_id: str) -> None:
        def run() -> None:
            stored = self._open(ticket_id)
            if person_id in stored.requesters:
                raise SinkDataError("already a requester")
            stored.requesters.add(person_id)

        self._call("add_requester", ticket_id, run)

    def find_note(self, ticket_id: str, note: OutboundNote) -> str | None:
        def run() -> str | None:
            notes = self.tickets[ticket_id].notes
            return next((i for i, found in notes.items() if found == note), None)

        return self._call("find_note", f"{ticket_id}:{note.event_id}", run)

    def add_note(self, ticket_id: str, note: OutboundNote) -> str:
        def run() -> str:
            stored = self._open(ticket_id)
            comment_id = self._new_id()
            stored.notes[comment_id] = note
            return comment_id

        return self._call("add_note", f"{ticket_id}:{note.event_id}", run)
