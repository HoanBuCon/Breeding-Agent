"""What a change of status in the external ticket system does to a ticket here
(INTEGRATION_SRS 3.3, 3.4). Pure: no database, no clock.
"""

from collections import deque
from dataclasses import dataclass

from helpdesk.core.integrations import RemoteStatus
from helpdesk.models.enums import (
    FINAL_TICKET_STATUSES,
    SyncConflictKind,
    TicketStatus,
)
from helpdesk.services.tickets.transitions import TRANSITIONS

# ``new`` over there changes nothing here.
_TARGETS = {
    RemoteStatus.WORKING: TicketStatus.IN_PROGRESS,
    RemoteStatus.WAITING: TicketStatus.PENDING_USER,
    RemoteStatus.SOLVED: TicketStatus.RESOLVED,
    RemoteStatus.CLOSED: TicketStatus.CLOSED,
}
# Never passed through on the way: each of these is a decision of its own.
_NOT_A_STEP = frozenset(
    {
        TicketStatus.CANCELLED,
        TicketStatus.REJECTED,
        TicketStatus.PENDING_APPROVAL,
        TicketStatus.CLOSED,
    }
)


@dataclass(frozen=True)
class Resolution:
    """``path`` are the statuses to go through. ``push_ours``: this side is right and is sent
    again. ``hold``: nothing more is exchanged until an IT admin looks."""

    path: tuple[TicketStatus, ...] = ()
    conflict: SyncConflictKind | None = None
    push_ours: bool = False
    hold: bool = False


def path_to(current: TicketStatus, target: TicketStatus) -> tuple[TicketStatus, ...]:
    """The shortest chain of allowed transitions; empty when there already."""
    queue: deque[tuple[TicketStatus, tuple[TicketStatus, ...]]] = deque([(current, ())])
    visited = {current}
    while queue:
        status, path = queue.popleft()
        if status == target:
            return path
        for following in TicketStatus:
            allowed = following == target or following not in _NOT_A_STEP
            if following in TRANSITIONS[status] and following not in visited and allowed:
                visited.add(following)
                queue.append((following, (*path, following)))
    raise ValueError(f"no way from {current.value} to {target.value}")


def resolve_status(
    current: TicketStatus,
    theirs: RemoteStatus,
    *,
    changed_here: bool,
    reopened_after_solution: bool = False,
) -> Resolution:
    """``theirs`` changed over there since it was last seen. ``changed_here``: the status changed
    here too and has not been sent yet. ``reopened_after_solution``: the requester reopened the
    ticket here after they solved it, and they have not been told yet."""
    if current in FINAL_TICKET_STATUSES:
        if theirs == RemoteStatus.CLOSED:
            return Resolution()
        if changed_here:
            return Resolution(conflict=SyncConflictKind.ENDED_HERE_WINS, push_ours=True)
        return Resolution(conflict=SyncConflictKind.CHANGED_AFTER_END, hold=True)
    if current == TicketStatus.PENDING_APPROVAL:
        if theirs == RemoteStatus.WAITING:
            return Resolution()
        if theirs == RemoteStatus.CLOSED:
            return Resolution(conflict=SyncConflictKind.CLOSED_BEFORE_DECISION, hold=True)
        return Resolution(conflict=SyncConflictKind.WAITING_FOR_APPROVAL, push_ours=True)
    if theirs == RemoteStatus.NEW:
        return Resolution()
    if reopened_after_solution and theirs in (RemoteStatus.SOLVED, RemoteStatus.CLOSED):
        # A closed ticket over there cannot be opened again from here.
        closed = theirs == RemoteStatus.CLOSED
        return Resolution(
            conflict=SyncConflictKind.REOPENED_HERE_WINS, push_ours=not closed, hold=closed
        )
    path = path_to(current, _TARGETS[theirs])
    overridden = changed_here and bool(path)
    return Resolution(path, conflict=SyncConflictKind.BOTH_CHANGED if overridden else None)
