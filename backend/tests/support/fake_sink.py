"""An external ticket system in memory, with the habits of the real one that matter: statuses of
its own that several of ours share, a closed ticket takes no change, nothing stops two tickets
with the same reference, and every change moves the modification time of the ticket. The
``tech_*`` methods are a technician working over there.

``hook(operation, key, phase)`` is called before and after every call, so that a test can make
the process die or the system fail at that point.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from helpdesk.core.clock import Clock
from helpdesk.core.integrations import (
    Assignee,
    Changes,
    CheckOutcome,
    CheckResult,
    ExternalAccount,
    ExternalComment,
    ExternalFields,
    ExternalTicket,
    NoteKind,
    OutboundNote,
    OutboundTicket,
    RemoteStatus,
    RemoteValues,
    RenderedTicket,
    Requester,
    SinkDataError,
)

STATUS_OF = {
    "new": "new",
    "triaged": "working",
    "in_progress": "working",
    "pending_user": "waiting",
    "pending_approval": "waiting",
    "resolved": "solved",
    "closed": "closed",
    "rejected": "closed",
    "cancelled": "closed",
}
_PRIORITIES = ("P1", "P2", "P3", "P4")
WRITES = ("create", "update", "add_requester", "add_note")

Hook = Callable[[str, str, str], None]


@dataclass
class Stored:
    fields: ExternalFields
    modified_at: datetime = datetime(2026, 1, 1, tzinfo=UTC)
    requesters: set[str] = field(default_factory=set)
    deleted: bool = False
    notes: dict[str, OutboundNote] = field(default_factory=dict)
    comments: list[ExternalComment] = field(default_factory=list)
    assignees: tuple[Assignee, ...] = ()
    solved_at: datetime | None = None

    @property
    def closed(self) -> bool:
        return self.fields["status"] == "closed"


class FakeSink:
    def __init__(self, clock: Clock) -> None:
        self.clock = clock
        self.tickets: dict[str, Stored] = {}
        self.people: dict[str, str] = {}
        self.accounts: dict[str, ExternalAccount] = {}
        self.unreadable: set[str] = set()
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

    def id_of(self, reference: str) -> str:
        (found,) = [i for i, t in self.tickets.items() if t.fields["reference"] == reference]
        return found

    def _touch(self, stored: Stored) -> None:
        stored.modified_at = self.clock.now().replace(microsecond=0)

    def tech_set(self, ticket_id: str, **values: str) -> None:
        stored = self.tickets[ticket_id]
        stored.fields.update(values)
        if values.get("status") == "solved":
            stored.solved_at = self.clock.now()
        self._touch(stored)

    def tech_assign(self, ticket_id: str, *assignees: Assignee) -> None:
        self.tickets[ticket_id].assignees = assignees
        self._touch(self.tickets[ticket_id])

    def tech_comment(
        self,
        ticket_id: str,
        text: str,
        *,
        public: bool = True,
        own_mark: tuple[str, int] | None = None,
    ) -> str:
        comment_id = self._new_id()
        stored = self.tickets[ticket_id]
        if public:
            stored.comments.append(
                ExternalComment(comment_id, "Trần Kỹ Thuật", text, self.clock.now(), own_mark)
            )
        self._touch(stored)
        return comment_id

    def tech_delete(self, ticket_id: str, *, purge: bool = False) -> None:
        if purge:
            del self.tickets[ticket_id]
            return
        self.tickets[ticket_id].deleted = True
        self._touch(self.tickets[ticket_id])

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
        values = self.meaning(stored.fields)
        return ExternalTicket(
            ticket_id,
            dict(stored.fields),
            frozenset(stored.requesters),
            stored.deleted,
            stored.closed,
            values.status,
            values.priority,
            stored.assignees,
            stored.modified_at,
            stored.solved_at,
        )

    def _open(self, ticket_id: str) -> Stored:
        stored = self.tickets[ticket_id]
        if stored.closed:
            raise SinkDataError("closed tickets take no change")
        return stored

    def diagnose(self) -> list[CheckResult]:
        return [CheckResult("kết nối", CheckOutcome.OK)]

    def close(self) -> None:
        pass

    def begin_cycle(self) -> None:
        self._call("begin_cycle", "", lambda: None)

    def mapped(self, status: str, priority: str) -> ExternalFields:
        return {"status": STATUS_OF[status], "priority": priority}

    def meaning(self, fields: ExternalFields) -> RemoteValues:
        status, priority = fields.get("status"), fields.get("priority")
        return RemoteValues(
            None if status is None else RemoteStatus(str(status)),
            str(priority) if priority in _PRIORITIES else None,
        )

    def render(self, ticket: OutboundTicket) -> RenderedTicket:
        self.sent.append(ticket)
        fields: ExternalFields = {
            "reference": ticket.reference,
            "title": ticket.subject,
            "body": ticket.description,
            "type": ticket.type,
            **self.mapped(ticket.status, ticket.priority),
        }
        return RenderedTicket(fields, closes=fields["status"] == "closed")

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

    def changes_since(self, moment: datetime | None) -> Changes:
        def run() -> Changes:
            found = sorted(
                (
                    self._external(ticket_id)
                    for ticket_id, t in self.tickets.items()
                    if moment is None or t.modified_at >= moment
                ),
                key=lambda t: (t.modified_at, int(t.id)),
            )
            return Changes(
                tuple(t for t in found if t.id not in self.unreadable),
                tuple(t.id for t in found if t.id in self.unreadable),
            )

        return self._call("changes", "" if moment is None else moment.isoformat(), run)

    def public_comments(self, ticket_id: str) -> list[ExternalComment]:
        def run() -> list[ExternalComment]:
            if ticket_id in self.unreadable:
                raise SinkDataError("unreadable comments")
            return list(self.tickets[ticket_id].comments)

        return self._call("comments", ticket_id, run)

    def account_of(self, person_id: str) -> ExternalAccount | None:
        return self._call("account", person_id, lambda: self.accounts.get(person_id))

    def web_url(self, ticket_id: str) -> str:
        return f"https://desk.example.test/tickets/{ticket_id}"

    def create(self, fields: ExternalFields) -> str:
        def run() -> str:
            ticket_id = self._new_id()
            self.tickets[ticket_id] = Stored({"status": "new", **fields})
            self._touch(self.tickets[ticket_id])
            return ticket_id

        return self._call("create", str(fields["reference"]), run, fields)

    def update(self, ticket_id: str, fields: ExternalFields) -> None:
        def run() -> None:
            stored = self._open(ticket_id)
            stored.fields.update({k: v for k, v in fields.items() if k not in self.ignored_fields})
            if fields.get("status") == "solved":
                stored.solved_at = self.clock.now()
            self._touch(stored)

        self._call("update", ticket_id, run, fields)

    def find_person(self, requester: Requester) -> str | None:
        return self._call("find_person", requester.code, lambda: self.people.get(requester.code))

    def add_requester(self, ticket_id: str, person_id: str) -> None:
        def run() -> None:
            stored = self._open(ticket_id)
            if person_id in stored.requesters:
                raise SinkDataError("already a requester")
            stored.requesters.add(person_id)
            self._touch(stored)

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
            if note.kind is NoteKind.REQUESTER_REPLY:
                stored.comments.append(
                    ExternalComment(
                        comment_id,
                        "agent67-svc",
                        note.text or "",
                        self.clock.now(),
                        (note.reference, note.event_id),
                    )
                )
            self._touch(stored)
            return comment_id

        return self._call("add_note", f"{ticket_id}:{note.event_id}", run)
