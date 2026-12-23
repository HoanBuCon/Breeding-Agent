"""Moves the ticket desk between this system and the external one (FR-INT-14, INTEGRATION_SRS 6).

Both sides are first brought to agree on every open ticket, then compared one by one; the record
of which system is in use is written only when nothing differs. The caller holds the worker lock
for the whole time and has made sure the API is stopped. Every step can be run again: tickets
already copied are never created a second time.
"""

from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from helpdesk.core.clock import Clock
from helpdesk.core.config import PolicyMode, TicketDesk
from helpdesk.core.errors import DomainError
from helpdesk.core.integrations import RemoteStatus, TicketSink
from helpdesk.models.enums import FINAL_TICKET_STATUSES, SyncState, TicketStatus
from helpdesk.models.integration import IntegrationState, TicketSync
from helpdesk.models.itsm import Ticket
from helpdesk.policy.context import Action, ActionContext, ActionType
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services import audit
from helpdesk.services.integration import records
from helpdesk.services.integration.pull import pull_changes
from helpdesk.services.integration.push import push_tickets
from helpdesk.services.state_view import SqlStateView, stored_ticket_desk

_REQUEST_ID = "switch-desk"
_FINAL = [status.value for status in FINAL_TICKET_STATUSES]


@dataclass(frozen=True)
class Difference:
    ticket_number: str
    reason: str


@dataclass(frozen=True)
class SwitchReport:
    """``changed`` is False when nothing was written: the desk already was the wanted one, or
    ``differences`` stand in the way. ``accepted`` were let through on request."""

    changed: bool
    compared: int = 0
    skipped: int = 0
    differences: tuple[Difference, ...] = ()
    accepted: tuple[Difference, ...] = ()


class DeskSwitch:
    """``sessions`` use the application role; ``owner_sessions`` may write the record."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        owner_sessions: sessionmaker[Session],
        clock: Clock,
        sink: TicketSink,
        policy: PolicyEngine,
        ensure_lock: Callable[[], None],
        *,
        policy_mode: PolicyMode = "enforce",
    ) -> None:
        self._sessions = sessions
        self._owner_sessions = owner_sessions
        self._clock = clock
        self._sink = sink
        self._policy = policy
        self._ensure_lock = ensure_lock
        self._policy_mode: PolicyMode = policy_mode

    def run(
        self, target: TicketDesk, *, include_closed: bool = False, accept_conflicts: bool = False
    ) -> SwitchReport:
        with self._sessions() as session:
            current = stored_ticket_desk(session)
        to_external = target is not TicketDesk.CORE
        # Ended tickets can still be asked for after the switch.
        if current == target.value and not (include_closed and to_external):
            return SwitchReport(changed=False)
        self._sink.begin_cycle()
        skipped = 0
        if to_external:
            skipped = self._choose_tickets(include_closed)
            if current != target.value:
                self._make_ours_stand()
            push_tickets(self._sessions, self._clock, self._sink, self._ensure_lock)
        else:
            pull_changes(
                self._sessions,
                self._clock,
                self._sink,
                self._policy,
                self._ensure_lock,
                policy_mode=self._policy_mode,
                everything=True,
            )
            push_tickets(self._sessions, self._clock, self._sink, self._ensure_lock)

        compared, differences, held = self._compare(to_external, include_closed)
        accepted = held if accept_conflicts else []
        if not accept_conflicts:
            differences += held
        if differences or current == target.value:
            return SwitchReport(
                changed=False,
                compared=compared,
                skipped=skipped,
                differences=tuple(differences),
                accepted=tuple(accepted),
            )
        self._record(current, target, compared, skipped, len(accepted))
        return SwitchReport(
            changed=True, compared=compared, skipped=skipped, accepted=tuple(accepted)
        )

    def _choose_tickets(self, include_closed: bool) -> int:
        """Mark the ended tickets that were never copied so that the worker leaves them alone, or
        take the mark off. Returns how many are left out."""
        with self._sessions() as session:
            if include_closed:
                session.execute(
                    update(TicketSync)
                    .where(TicketSync.state == SyncState.SKIPPED.value)
                    .values(state=SyncState.PENDING.value, next_attempt_at=None)
                )
                session.commit()
                return 0
            ended = session.scalars(
                records.with_sync(select(Ticket.id)).where(
                    Ticket.status.in_(_FINAL), TicketSync.external_id.is_(None)
                )
            ).all()
            for ticket_id in ended:
                records.save_sync(session, ticket_id, state=SyncState.SKIPPED.value)
            session.commit()
        return len(ended)

    def _make_ours_stand(self) -> None:
        """While the desk was here this side was right: forget what was last agreed, so that
        every difference in an open ticket already copied is sent."""
        with self._sessions() as session:
            linked = session.execute(
                select(TicketSync.ticket_id, TicketSync.external_id)
                .join(Ticket, Ticket.id == TicketSync.ticket_id)
                .where(TicketSync.external_id.is_not(None), Ticket.status.not_in(_FINAL))
            ).all()
        for ticket_id, external_id in linked:
            remote = self._sink.read(str(external_id))
            with self._sessions() as session:
                if remote is None or remote.is_deleted:
                    records.save_sync(session, ticket_id, state=SyncState.CONFLICT.value)
                else:
                    seen = {
                        "status": remote.status,
                        "priority": remote.priority,
                        "assignees": [person.id for person in remote.assignees],
                    }
                    records.save_sync(
                        session,
                        ticket_id,
                        state=SyncState.PENDING.value,
                        snapshot={},
                        seen={k: v for k, v in seen.items() if v is not None},
                        attempts=0,
                        next_attempt_at=None,
                        checked_at=None,
                        last_error=None,
                        pull_error=None,
                    )
                session.commit()

    def _compare(
        self, to_external: bool, include_closed: bool
    ) -> tuple[int, list[Difference], list[Difference]]:
        """``(compared, differences, held)``: ``held`` are tickets kept aside as conflicts."""
        query = records.with_sync(
            select(
                Ticket.number,
                Ticket.status,
                Ticket.priority,
                TicketSync.external_id,
                records.EFFECTIVE_STATE,
                TicketSync.last_error,
                TicketSync.pull_error,
            )
        ).order_by(Ticket.id)
        if not (include_closed and to_external):
            # An ended ticket is left out, unless the other side worked on it again.
            query = query.where(
                or_(
                    Ticket.status.not_in(_FINAL),
                    records.EFFECTIVE_STATE.in_([SyncState.CONFLICT.value]),
                )
            )
        with self._sessions() as session:
            rows = session.execute(query).all()
        compared = 0
        differences: list[Difference] = []
        held: list[Difference] = []
        for number, status, priority, external_id, state, error, pull_error in rows:
            compared += 1
            if state == SyncState.CONFLICT.value:
                held.append(Difference(number, error or "đang có xung đột chưa xử lý"))
                continue
            # Going back, a ticket that never reached the other side has nothing to bring.
            if not to_external and external_id is None:
                continue
            if pull_error:
                differences.append(Difference(number, pull_error))
            elif state != SyncState.SYNCED.value or external_id is None:
                differences.append(Difference(number, error or "chưa đẩy được"))
            elif problem := self._differs(number, status, priority, external_id, to_external):
                differences.append(Difference(number, problem))
        return compared, differences, held

    def _differs(
        self, number: str, status: str, priority: str, external_id: str, to_external: bool
    ) -> str | None:
        remote = self._sink.read(external_id)
        if remote is None or remote.is_deleted:
            return "bản ở bên ngoài không còn"
        ours = self._sink.meaning(self._sink.mapped(TicketStatus(status).value, priority))
        wrong = []
        if to_external and remote.fields.get("reference") != number:
            wrong.append("mã ticket")
        # "New" over there changes nothing here, so it is no difference on the way back.
        if remote.status != ours.status and (to_external or remote.status != RemoteStatus.NEW):
            wrong.append("trạng thái")
        if remote.priority != ours.priority:
            wrong.append("mức ưu tiên")
        return f"khác nhau ở: {', '.join(wrong)}" if wrong else None

    def _record(
        self, current: str, target: TicketDesk, compared: int, skipped: int, accepted: int
    ) -> None:
        ctx = ActionContext(channel="system", policy_mode=self._policy_mode, request_id=_REQUEST_ID)
        action = Action(type=ActionType.SWITCH_DESK)
        self._ensure_lock()
        with self._owner_sessions() as session:
            decision = self._policy.check(action, ctx, SqlStateView(session))
            if decision.outcome != "allow":
                raise DomainError("switch_denied", "Quy tắc không cho chuyển nơi xử lý ticket.")
            session.execute(
                update(IntegrationState).values(
                    ticket_desk=target.value, updated_at=self._clock.now()
                )
            )
            audit.succeed(
                session,
                self._clock,
                ctx,
                action.type,
                decision,
                audit.AuditTarget("integration_state", 1),
                details={
                    "from": current,
                    "to": target.value,
                    "compared": compared,
                    "skipped": skipped,
                    "accepted_conflicts": accepted,
                },
            )
            session.commit()
