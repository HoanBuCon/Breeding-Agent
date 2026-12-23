"""Sends tickets to the external ticket system (FR-INT-01..04, 07, 10, 13).

No transaction is open while the external system is called (TH-09): every step reads or records in
a short transaction of its own, so a process that dies at any point is picked up again by the next
cycle. ``ensure_lock`` raises when this process is no longer the only worker.

A status or priority that both sides changed is not sent: the next read decides which one stands.
"""

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from helpdesk.core.clock import Clock
from helpdesk.core.errors import DomainError
from helpdesk.core.integrations import (
    REFERENCE_FIELD,
    STATUS_FIELD,
    TITLE_FIELD,
    ExternalFields,
    ExternalTicket,
    RemoteStatus,
    RenderedTicket,
    SinkDataError,
    TemporarySinkError,
    TicketSink,
    UnreachableSinkError,
)
from helpdesk.models.enums import SyncState
from helpdesk.services.integration import records
from helpdesk.services.integration.outbound import Outbound, read_outbound

_JUDGED_FIELDS = (STATUS_FIELD, "priority")
# A create that timed out may still be running over there; looking again sooner could miss it.
MIN_RETRY_DELAY = timedelta(seconds=30)
MAX_RETRY_DELAY = timedelta(hours=1)
REQUESTER_RECHECK = timedelta(hours=1)
# This many in a row and the system as a whole is taken to be in trouble.
MAX_CONSECUTIVE_FAILURES = 3

logger = logging.getLogger(__name__)

EnsureLock = Callable[[], None]


class _Conflict(Exception):
    """The ticket over there is not one this ticket may be written to."""


def push_tickets(
    session_factory: sessionmaker[Session],
    clock: Clock,
    sink: TicketSink,
    ensure_lock: EnsureLock,
    *,
    only: set[int] | None = None,
) -> None:
    """Copy every ticket that is due, or those of ``only`` among them. A ticket that cannot be
    copied does not stop the others; raises ``UnreachableSinkError`` when the system itself cannot
    be used."""
    with session_factory() as session:
        due = records.due_ticket_ids(session, clock.now())
    failures_in_a_row = 0
    for ticket_id in due:
        if only is not None and ticket_id not in only:
            continue
        push = _Push(session_factory, clock, sink, ensure_lock, ticket_id)
        try:
            push.run()
            failures_in_a_row = 0
        except UnreachableSinkError:
            raise
        except TemporarySinkError as error:
            push.retry_later(error.message)
            failures_in_a_row += 1
            if failures_in_a_row >= MAX_CONSECUTIVE_FAILURES:
                raise UnreachableSinkError(error.message) from error
        except SinkDataError as error:
            push.stop(SyncState.FAILED, error.message)
        except _Conflict as conflict:
            push.stop(SyncState.CONFLICT, str(conflict))
        except DomainError as error:
            if error.code == "worker_lock_lost":
                raise
            push.retry_later(error.message)
        except Exception as error:
            # One ticket that trips a defect must not stop the others; the trace is in the log.
            logger.exception("ticket %s not copied", ticket_id)
            push.retry_later(type(error).__name__)


class _Push:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        clock: Clock,
        sink: TicketSink,
        ensure_lock: EnsureLock,
        ticket_id: int,
    ) -> None:
        self._session_factory = session_factory
        self._clock = clock
        self._sink = sink
        self._ensure_lock = ensure_lock
        self._ticket_id = ticket_id
        self._last_event_id = 0
        self._attempts = 0
        self._seen: dict[str, Any] = {}

    def _save(self, **values: Any) -> None:
        with self._session_factory() as session:
            records.save_sync(session, self._ticket_id, **values)
            session.commit()

    def retry_later(self, error: str) -> None:
        attempts = self._attempts + 1
        delay = min(MIN_RETRY_DELAY * 2 ** min(attempts - 1, 20), MAX_RETRY_DELAY)
        self._save(
            state=SyncState.PENDING.value,
            attempts=attempts,
            next_attempt_at=self._clock.now() + delay,
            last_error=error,
        )

    def stop(self, state: SyncState, error: str) -> None:
        """Leave the ticket until somebody asks for a retry or, when failed, it changes."""
        logger.warning("ticket %s not copied: %s", self._ticket_id, error)
        self._save(
            state=state.value,
            attempts=self._attempts + 1,
            next_attempt_at=None,
            last_event_id=self._last_event_id,
            last_error=error,
        )

    def run(self) -> None:
        with self._session_factory() as session:
            row = records.sync_row(session, self._ticket_id)
            outbound = read_outbound(session, self._ticket_id)
        self._last_event_id = outbound.last_event_id
        self._attempts = row.attempts if row else 0
        snapshot: ExternalFields = dict(row.snapshot) if row else {}
        self._seen = dict(row.seen) if row else {}
        rendered = self._sink.render(outbound.ticket)

        external_id = row.external_id if row else None
        if external_id is None:
            external_id = self._adopt_or_create(rendered)
        actual = self._read(external_id)

        attached, check_at = self._attach_requester(
            outbound, actual, attached=bool(row and row.requester_attached)
        )
        self._add_notes(outbound, actual)
        sending = self._seen.get("sending", {})
        records.adopt_arrived(snapshot, sending, self._sink.meaning(sending), actual)
        contested = self._contested(rendered, snapshot, actual)
        actual, sent = self._send_changes(rendered, snapshot, actual, contested)
        self._confirm(
            rendered,
            snapshot,
            actual,
            sent=sent,
            contested=contested,
            attached=attached,
            check_at=check_at,
        )

    def _last_seen(self, name: str, snapshot: ExternalFields) -> str | None:
        return self._seen.get(name) or getattr(self._sink.meaning(snapshot), name)

    def _contested(
        self, rendered: RenderedTicket, snapshot: ExternalFields, actual: ExternalTicket
    ) -> set[str]:
        """The status and priority that changed here and also over there since last seen."""
        ours = self._sink.meaning(rendered.fields)
        sending = self._sink.meaning(self._seen.get("sending", {}))
        contested = set()
        for name in _JUDGED_FIELDS:
            theirs = getattr(actual, name)
            last = self._last_seen(name, snapshot)
            if (
                last is not None
                and theirs is not None
                and theirs not in (last, getattr(ours, name), getattr(sending, name))
                and rendered.fields[name] != snapshot.get(name)
            ):
                contested.add(name)
        return contested

    def _adopt_or_create(self, rendered: RenderedTicket) -> str:
        reference = str(rendered.fields[REFERENCE_FIELD])
        matches = [
            found
            for found in self._sink.find_by_reference(reference)
            if str(found.fields[REFERENCE_FIELD]).casefold() == reference.casefold()
        ]
        if len(matches) > 1:
            raise _Conflict(f"Bên ngoài có {len(matches)} ticket cùng mã {reference}.")
        if matches:
            found = matches[0]
            # After a database is built anew, an old ticket over there can carry the same number.
            if found.is_deleted or found.fields[TITLE_FIELD] != rendered.fields[TITLE_FIELD]:
                raise _Conflict(
                    f"Ticket mang mã {reference} ở bên ngoài (id {found.id}) đã bị xóa hoặc "
                    "khác tiêu đề, không ghi đè."
                )
            external_id = found.id
        else:
            external_id = self._create(rendered)
        self._save(external_id=external_id, external_url=self._sink.web_url(external_id))
        return external_id

    def _create(self, rendered: RenderedTicket) -> str:
        fields = dict(rendered.fields)
        if rendered.closes:
            # Comments and the requester cannot be added to a closed ticket: closed last.
            del fields[STATUS_FIELD]
        born = self._sink.meaning(fields)
        self._seen = {"status": born.status or RemoteStatus.NEW, "priority": born.priority}
        # Recorded first: if this process dies now, nobody looks again while the create may
        # still be running over there.
        self._save(
            state=SyncState.PENDING.value,
            next_attempt_at=self._clock.now() + MIN_RETRY_DELAY,
            seen=self._seen,
        )
        self._ensure_lock()
        return self._sink.create(fields)

    def _read(self, external_id: str) -> ExternalTicket:
        actual = self._sink.read(external_id)
        if actual is None or actual.is_deleted:
            raise _Conflict(f"Ticket id {external_id} ở bên ngoài đã bị xóa.")
        return actual

    def _attach_requester(
        self, outbound: Outbound, actual: ExternalTicket, *, attached: bool
    ) -> tuple[bool, datetime | None]:
        """Whether the requester is attached and when to try again (FR-INT-04)."""
        requester = outbound.ticket.requester
        if attached or requester is None or actual.is_closed:
            return attached, None
        person_id = self._sink.find_person(requester)
        if person_id is None:
            return False, self._clock.now() + REQUESTER_RECHECK
        if person_id not in actual.requester_ids:
            self._ensure_lock()
            self._sink.add_requester(actual.id, person_id)
        return True, None

    def _add_notes(self, outbound: Outbound, actual: ExternalTicket) -> None:
        for note in outbound.notes:
            comment_id = self._sink.find_note(actual.id, note)
            if comment_id is None:
                if actual.is_closed:
                    raise _Conflict("Ticket ở bên ngoài đã đóng nên không thêm được ghi chú.")
                self._ensure_lock()
                comment_id = self._sink.add_note(actual.id, note)
            with self._session_factory() as session:
                records.add_comment_link(
                    session, self._ticket_id, note.event_id, comment_id, self._clock.now()
                )
                session.commit()

    def _send_changes(
        self,
        rendered: RenderedTicket,
        snapshot: ExternalFields,
        actual: ExternalTicket,
        contested: set[str],
    ) -> tuple[ExternalTicket, set[str]]:
        """Send what changed here since both sides last agreed, so that what only the other side
        changed stays. The reference is ours whatever happened to it."""
        changes = {
            name: value
            for name, value in rendered.fields.items()
            if name not in contested
            and actual.fields.get(name) != value
            and (name == REFERENCE_FIELD or snapshot.get(name) != value)
        }
        if actual.is_closed:
            changes.pop(REFERENCE_FIELD, None)
            if changes:
                raise _Conflict("Ticket ở bên ngoài đã đóng nên không sửa được.")
        if not changes:
            return actual, set()
        # Recorded first, so that the next read knows this change as ours if the process dies.
        intent = {name: changes[name] for name in _JUDGED_FIELDS if name in changes}
        self._save(seen={**self._seen, "sending": intent})
        self._sink.update(actual.id, changes)
        updated = self._read(actual.id)
        unconfirmed = sorted(
            name for name, value in changes.items() if updated.fields.get(name) != value
        )
        if unconfirmed:
            raise SinkDataError(f"Đọc lại không khớp ở trường: {', '.join(unconfirmed)}.")
        return updated, set(changes)

    def _confirm(
        self,
        rendered: RenderedTicket,
        snapshot: ExternalFields,
        actual: ExternalTicket,
        *,
        sent: set[str],
        contested: set[str],
        attached: bool,
        check_at: datetime | None,
    ) -> None:
        confirmed = {
            name: value
            for name, value in rendered.fields.items()
            if value in (actual.fields.get(name), snapshot.get(name))
        }
        confirmed |= {name: snapshot[name] for name in contested if name in snapshot}
        ours = self._sink.meaning(rendered.fields)
        seen = {key: value for key, value in self._seen.items() if key != "sending"}
        for name in _JUDGED_FIELDS:
            if name in sent or actual.fields.get(name) == rendered.fields[name]:
                seen[name] = getattr(actual, name)
            else:
                # A change over there that was not overwritten stays to be read.
                seen[name] = self._last_seen(name, snapshot) or getattr(ours, name)
        values: dict[str, Any] = {
            "state": SyncState.SYNCED.value,
            "synced_at": self._clock.now(),
        }
        if contested:
            values = {"state": SyncState.PENDING.value, "checked_at": None}
        self._save(
            **values,
            snapshot=confirmed,
            seen=seen,
            last_event_id=self._last_event_id,
            requester_attached=attached,
            requester_check_at=check_at,
            attempts=0,
            next_attempt_at=None,
            last_error=None,
        )
