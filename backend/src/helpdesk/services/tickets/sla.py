"""SLA arithmetic in working hours (SRS A3, FR-TKT-07). Pure: no database, no clock.

Working time is 08:00-17:30 Monday to Friday in Vietnam, no public holidays.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta

from helpdesk.core.clock import VIETNAM_TIME
from helpdesk.models.enums import Priority

WORK_START = time(8, 0)
WORK_END = time(17, 30)
WORKING_DAY = timedelta(hours=9, minutes=30)
_SATURDAY = 5


@dataclass(frozen=True, slots=True)
class SlaTargets:
    respond: timedelta
    resolve: timedelta


SLA_TARGETS: dict[Priority, SlaTargets] = {
    Priority.P1: SlaTargets(timedelta(minutes=30), timedelta(hours=4)),
    Priority.P2: SlaTargets(timedelta(hours=1), WORKING_DAY),
    Priority.P3: SlaTargets(timedelta(hours=4), 3 * WORKING_DAY),
    Priority.P4: SlaTargets(WORKING_DAY, 5 * WORKING_DAY),
}


def _window(day: datetime) -> tuple[datetime, datetime]:
    return (
        datetime.combine(day.date(), WORK_START, VIETNAM_TIME),
        datetime.combine(day.date(), WORK_END, VIETNAM_TIME),
    )


def _is_workday(day: datetime) -> bool:
    return day.weekday() < _SATURDAY


def _next_opening(day: datetime) -> datetime:
    """08:00 of the first working day after ``day``."""
    following = day + timedelta(days=1)
    while not _is_workday(following):
        following += timedelta(days=1)
    return _window(following)[0]


def _next_working_moment(moment: datetime) -> datetime:
    local = moment.astimezone(VIETNAM_TIME)
    if not _is_workday(local):
        return _next_opening(local)
    opening, closing = _window(local)
    if local < opening:
        return opening
    if local >= closing:
        return _next_opening(local)
    return local


def add_working_time(start: datetime, duration: timedelta) -> datetime:
    """``start`` plus ``duration`` of working time; a start outside working hours counts from the
    next opening. Ends exactly at closing time rather than at the next morning."""
    if duration < timedelta(0):
        raise ValueError("duration must not be negative")
    cursor = _next_working_moment(start)
    remaining = duration
    while True:
        closing = _window(cursor)[1]
        if remaining <= closing - cursor:
            return (cursor + remaining).astimezone(UTC)
        remaining -= closing - cursor
        cursor = _next_opening(cursor)


def working_time_between(start: datetime, end: datetime) -> timedelta:
    if end <= start:
        return timedelta(0)
    first = start.astimezone(VIETNAM_TIME)
    last = end.astimezone(VIETNAM_TIME)
    total = timedelta(0)
    day = first
    while day.date() <= last.date():
        if _is_workday(day):
            opening, closing = _window(day)
            total += max(timedelta(0), min(last, closing) - max(first, opening))
        day += timedelta(days=1)
    return total


def initial_deadlines(created_at: datetime, priority: Priority) -> tuple[datetime, datetime]:
    """(response due, resolution due)."""
    targets = SLA_TARGETS[priority]
    return (
        add_working_time(created_at, targets.respond),
        add_working_time(created_at, targets.resolve),
    )


def deadlines_for(
    created_at: datetime, priority: Priority, paused: timedelta
) -> tuple[datetime, datetime]:
    """The deadlines of a ticket whose priority changed after it was opened: counted again from
    the creation time, the resolution one moved by the working time the clock was paused."""
    response_due, resolve_due = initial_deadlines(created_at, priority)
    return response_due, add_working_time(resolve_due, paused) if paused else resolve_due


def shifted_by_pause(
    resolve_due: datetime, paused_since: datetime, resumed_at: datetime
) -> tuple[datetime, timedelta]:
    """New resolution deadline after a pause, and the working time the pause lasted."""
    paused = working_time_between(paused_since, resumed_at)
    if paused == timedelta(0):
        return resolve_due, paused
    return add_working_time(resolve_due, paused), paused


def is_overdue(resolve_due: datetime, at: datetime) -> bool:
    return at > resolve_due
