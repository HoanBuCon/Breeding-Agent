"""Writes into one ticket here what was read about it from the external ticket system
(FR-INT-06, 07, 09, 12): one transaction, decided by the rules and audited like any change.

Three views are compared. ``seen`` of the sync row is what the other side held when last looked
at, so a difference means they changed it. ``snapshot`` is what was built from this side the last
time both agreed, so a difference from what is built now means it changed here.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock, local_iso
from helpdesk.core.integrations import (
    REFERENCE_FIELD,
    STATUS_FIELD,
    Assignee,
    ExternalComment,
    ExternalTicket,
    RemoteStatus,
    TicketSink,
)
from helpdesk.models.enums import (
    FINAL_TICKET_STATUSES,
    Priority,
    SyncConflictKind,
    SyncState,
    TicketEventType,
    TicketStatus,
)
from helpdesk.models.integration import TicketSync
from helpdesk.models.itsm import Ticket, TicketEvent
from helpdesk.models.org import Employee
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.integration import records
from helpdesk.services.integration.resolution import Resolution, resolve_status
from helpdesk.services.requests import catalog
from helpdesk.services.state_view import SqlStateView
from helpdesk.services.tickets import history, sla, transitions

# Written on every event that came from outside.
SOURCE_KEY = "source"
EXTERNAL_SOURCE = "external_desk"

_HELD_MESSAGES = {
    SyncConflictKind.CHANGED_AFTER_END: (
        "Ticket đã kết thúc ở đây nhưng bị đổi trạng thái ở bên ngoài, không mở lại."
    ),
    SyncConflictKind.CLOSED_BEFORE_DECISION: (
        "Ticket bị đóng ở bên ngoài khi còn chờ phê duyệt. Mở lại ở bên ngoài rồi thử lại."
    ),
    SyncConflictKind.REOPENED_HERE_WINS: (
        "Người yêu cầu đã mở lại nhưng ticket đã đóng ở bên ngoài."
    ),
    SyncConflictKind.DELETED_OVER_THERE: "Ticket đã bị xóa ở bên ngoài; bản ở đây được giữ.",
}


@dataclass(frozen=True)
class Reading:
    """What was read outside any transaction. ``assignee_id`` is the staff member here who is
    certainly the external assignee, and is only looked up when the assignees changed."""

    remote: ExternalTicket | None
    comments: tuple[ExternalComment, ...] = ()
    assignee_id: int | None = None
    assignee_name: str | None = None


class Application:
    def __init__(
        self,
        session: Session,
        ctx: ActionContext,
        sink: TicketSink,
        *,
        policy: PolicyEngine,
        clock: Clock,
        ticket_id: int,
    ) -> None:
        self._session = session
        self._ctx = ctx
        self._sink = sink
        self._policy = policy
        self._clock = clock
        self._ticket_id = ticket_id
        self._changes: dict[str, Any] = {}

    def run(self, reading: Reading) -> None:
        """The caller commits. A ticket held for an IT admin is left alone."""
        session = self._session
        ticket = session.get_one(Ticket, self._ticket_id, with_for_update=True)
        row = records.sync_row(session, self._ticket_id, lock=True)
        if row is None or row.state in records.HELD_STATES:
            return
        action = Action(type=ActionType.APPLY_EXTERNAL_CHANGE, ticket_id=ticket.id)
        decision = self._policy.check(action, self._ctx, SqlStateView(session))
        if decision.outcome != "allow":
            audit.deny(
                session, self._clock, self._ctx, action.type, decision, audit.on_ticket(ticket)
            )
            return
        remote = reading.remote
        if remote is None or remote.is_deleted:
            self._hold(row, SyncConflictKind.DELETED_OVER_THERE, ticket.status, None)
        else:
            self._apply(ticket, row, remote, reading)
        row.checked_at = self._clock.now()
        row.pull_error = None
        if self._changes:
            audit.succeed(
                session,
                self._clock,
                self._ctx,
                action.type,
                decision,
                audit.on_ticket(ticket),
                details={"ticket_number": ticket.number, **self._changes},
            )

    def _apply(
        self, ticket: Ticket, row: TicketSync, remote: ExternalTicket, reading: Reading
    ) -> None:
        seen: dict[str, Any] = dict(row.seen)
        snapshot: dict[str, Any] = dict(row.snapshot)
        matched = self._sink.meaning(snapshot)
        sending = seen.pop("sending", {})
        sent = self._sink.meaning(sending)
        records.adopt_arrived(snapshot, sending, sent, remote)

        def theirs_changed(name: str, value: str | None, last_match: str | None) -> bool:
            last = seen.get(name, last_match)
            # A value equal to what was being sent when the worker died is our own.
            return (
                value is not None and last is not None and value not in (last, getattr(sent, name))
            )

        if theirs_changed("priority", remote.priority, matched.priority):
            self._take_priority(ticket, snapshot, Priority(remote.priority))
        assignees = [person.id for person in remote.assignees]
        if assignees != seen.get("assignees", []):
            self._take_assignee(ticket, remote.assignees, reading)
            seen["assignees"] = assignees
            seen["assignee_name"] = reading.assignee_name
        self._copy_comments(ticket, reading.comments)
        if theirs_changed("status", remote.status, matched.status) and remote.status:
            self._take_status(ticket, row, snapshot, remote)

        now_seen = {"status": remote.status, "priority": remote.priority}
        seen |= {name: value for name, value in now_seen.items() if value is not None}
        row.seen = seen
        row.snapshot = snapshot
        row.external_url = self._sink.web_url(remote.id)
        renamed = remote.fields[REFERENCE_FIELD] != ticket.number
        if renamed and not remote.is_closed and row.state == SyncState.SYNCED.value:
            row.state = SyncState.PENDING.value

    def _changed_here(self, ticket: Ticket, snapshot: dict[str, Any], name: str) -> bool:
        ours = self._sink.mapped(ticket.status, ticket.priority)
        return name in snapshot and ours[name] != snapshot[name]

    def _matched(self, ticket: Ticket, snapshot: dict[str, Any], name: str) -> None:
        snapshot[name] = self._sink.mapped(ticket.status, ticket.priority)[name]

    def _take_status(
        self, ticket: Ticket, row: TicketSync, snapshot: dict[str, Any], remote: ExternalTicket
    ) -> None:
        theirs = RemoteStatus(remote.status)
        current = TicketStatus(ticket.status)
        reopened_at = self._unsent_reopen(ticket, row)
        solved_at = remote.solved_at
        resolution = resolve_status(
            current,
            theirs,
            # The statuses read the same before and after a reopen, so its event counts too.
            changed_here=reopened_at is not None
            or self._changed_here(ticket, snapshot, STATUS_FIELD),
            reopened_after_solution=reopened_at is not None
            and solved_at is not None
            and reopened_at > solved_at,
        )
        if resolution.hold and resolution.conflict is not None:
            self._hold(row, resolution.conflict, current.value, theirs.value)
            return
        self._log_conflict(ticket, resolution, current.value, theirs.value)
        if resolution.push_ours:
            # Without a matched value the next push takes this side as changed and sends it.
            snapshot.pop(STATUS_FIELD, None)
            row.state = SyncState.PENDING.value
            return
        for status in resolution.path:
            previous = TicketStatus(ticket.status)
            transitions.change_status(
                self._session,
                self._ctx,
                ticket,
                status,
                clock=self._clock,
                details={SOURCE_KEY: EXTERNAL_SOURCE},
            )
            catalog.follow_status_change(
                self._session,
                self._ctx,
                ticket,
                previous,
                policy=self._policy,
                clock=self._clock,
            )
        if resolution.path:
            ticket.priority_confirmed = True
            self._changes |= {"status_from": current.value, "status_to": ticket.status}
        # "New" over there changes nothing here, so what differs here is still to be sent.
        if theirs != RemoteStatus.NEW:
            self._matched(ticket, snapshot, STATUS_FIELD)

    def _unsent_reopen(self, ticket: Ticket, row: TicketSync) -> datetime | None:
        return self._session.scalar(
            select(func.max(TicketEvent.created_at)).where(
                TicketEvent.ticket_id == ticket.id,
                TicketEvent.event_type == TicketEventType.REOPENED.value,
                TicketEvent.id > row.last_event_id,
            )
        )

    def _take_priority(self, ticket: Ticket, snapshot: dict[str, Any], priority: Priority) -> None:
        if TicketStatus(ticket.status) in FINAL_TICKET_STATUSES:
            return
        previous = ticket.priority
        if previous != priority.value:
            if self._changed_here(ticket, snapshot, "priority"):
                self._record_conflict(
                    ticket.id, SyncConflictKind.BOTH_CHANGED, previous, priority.value
                )
            now = self._clock.now()
            ticket.priority = priority.value
            ticket.priority_confirmed = True
            ticket.sla_response_due, ticket.sla_resolve_due = sla.deadlines_for(
                ticket.created_at, priority, timedelta(seconds=ticket.sla_paused_seconds)
            )
            ticket.updated_at = now
            self._add_event(
                ticket,
                TicketEventType.PRIORITY_CHANGED,
                {"from": previous, "to": priority.value},
            )
            self._changes |= {"priority_from": previous, "priority_to": priority.value}
        self._matched(ticket, snapshot, "priority")

    def _take_assignee(
        self, ticket: Ticket, assignees: tuple[Assignee, ...], reading: Reading
    ) -> None:
        if TicketStatus(ticket.status) in FINAL_TICKET_STATUSES:
            return
        payload: dict[str, Any] = {}
        if reading.assignee_id is not None:
            staff = self._session.get_one(Employee, reading.assignee_id)
            payload = {
                "assignee_id": staff.id,
                "assignee_code": staff.code,
                "assignee_name": staff.full_name,
            }
        elif assignees:
            payload = {"external_assignee": reading.assignee_name}
        ticket.assignee_id = reading.assignee_id
        ticket.updated_at = self._clock.now()
        self._add_event(ticket, TicketEventType.ASSIGNED, payload)
        self._changes["assignee_changed"] = True

    def _copy_comments(self, ticket: Ticket, comments: tuple[ExternalComment, ...]) -> None:
        """Each comment once: it is not looked at again when edited over there."""
        session = self._session
        known = records.known_comment_ids(session, [comment.id for comment in comments])
        copied = 0
        for comment in comments:
            if comment.id in known:
                continue
            if comment.own_mark is not None and comment.own_mark[0] == ticket.number:
                self._link_own(ticket, comment.own_mark[1], comment.id)
                continue
            if not comment.text:
                continue
            event_id = self._add_event(
                ticket,
                TicketEventType.EXTERNAL_COMMENT,
                {
                    "text": comment.text,
                    "author": comment.author_name,
                    "written_at": local_iso(comment.written_at),
                },
            )
            records.add_comment_link(session, ticket.id, event_id, comment.id, self._clock.now())
            copied += 1
        if copied:
            ticket.updated_at = self._clock.now()
            self._changes["comments"] = copied

    def _link_own(self, ticket: Ticket, event_id: int, comment_id: str) -> None:
        """A comment of ours whose link was lost when the worker died after sending it."""
        event = self._session.get(TicketEvent, event_id)
        linked = records.linked_event_ids(self._session, ticket.id)
        if event is not None and event.ticket_id == ticket.id and event_id not in linked:
            records.add_comment_link(
                self._session, ticket.id, event_id, comment_id, self._clock.now()
            )

    def _add_event(
        self, ticket: Ticket, event_type: TicketEventType, payload: dict[str, Any]
    ) -> int:
        history.add_event(
            self._session,
            self._ctx,
            ticket,
            event_type,
            self._clock.now(),
            {**payload, SOURCE_KEY: EXTERNAL_SOURCE},
        )
        return self._session.execute(
            select(func.max(TicketEvent.id)).where(TicketEvent.ticket_id == ticket.id)
        ).scalar_one()

    def _record_conflict(
        self,
        ticket_id: int,
        kind: SyncConflictKind,
        core_value: str | None,
        external_value: str | None,
    ) -> None:
        records.add_conflict(
            self._session,
            ticket_id,
            kind,
            self._clock.now(),
            core_value=core_value,
            external_value=external_value,
        )
        self._changes["conflict"] = kind.value

    def _log_conflict(
        self, ticket: Ticket, resolution: Resolution, core_value: str, external_value: str
    ) -> None:
        if resolution.conflict is not None:
            self._record_conflict(ticket.id, resolution.conflict, core_value, external_value)

    def _hold(
        self,
        row: TicketSync,
        kind: SyncConflictKind,
        core_value: str | None,
        external_value: str | None,
    ) -> None:
        self._record_conflict(row.ticket_id, kind, core_value, external_value)
        row.state = SyncState.CONFLICT.value
        row.last_error = _HELD_MESSAGES[kind]
        row.next_attempt_at = None
