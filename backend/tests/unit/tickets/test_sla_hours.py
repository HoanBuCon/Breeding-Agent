from datetime import datetime, timedelta

import pytest

from helpdesk.core.clock import VIETNAM_TIME
from helpdesk.models.enums import Priority
from helpdesk.services.tickets import sla
from helpdesk.services.tickets.sla import WORKING_DAY


def vn(day: int, hour: int, minute: int = 0) -> datetime:
    """January 2026: the 5th is a Monday, the 9th a Friday, the 10th a Saturday."""
    return datetime(2026, 1, day, hour, minute, tzinfo=VIETNAM_TIME)


def hours(count: float) -> timedelta:
    return timedelta(hours=count)


@pytest.mark.parametrize(
    ("start", "duration", "expected"),
    [
        (vn(5, 9), hours(2), vn(5, 11)),
        (vn(5, 16), hours(2), vn(6, 8, 30)),
        (vn(5, 7), hours(1), vn(5, 9)),
        (vn(5, 20), hours(1), vn(6, 9)),
        (vn(9, 16), hours(2), vn(12, 8, 30)),
        (vn(10, 12), hours(1), vn(12, 9)),
        (vn(5, 8), WORKING_DAY, vn(5, 17, 30)),
        (vn(8, 8), 3 * WORKING_DAY, vn(12, 17, 30)),
    ],
    ids=[
        "inside the day",
        "overnight",
        "before opening",
        "after closing",
        "over the weekend",
        "from a saturday",
        "one working day",
        "three working days across a weekend",
    ],
)
def test_add_working_time(start: datetime, duration: timedelta, expected: datetime) -> None:
    assert sla.add_working_time(start, duration) == expected


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        (vn(5, 9), vn(5, 11), hours(2)),
        (vn(5, 16), vn(6, 9), hours(2.5)),
        (vn(5, 6), vn(5, 23), WORKING_DAY),
        (vn(9, 16), vn(12, 9), hours(2.5)),
        (vn(10, 8), vn(11, 20), timedelta(0)),
        (vn(5, 11), vn(5, 9), timedelta(0)),
        (
            vn(5, 12),
            vn(8, 12),
            3 * WORKING_DAY,
        ),
    ],
    ids=[
        "same day",
        "across the night",
        "whole day clipped to working hours",
        "across the weekend",
        "weekend only",
        "reversed interval",
        "several days",
    ],
)
def test_working_time_between(start: datetime, end: datetime, expected: timedelta) -> None:
    assert sla.working_time_between(start, end) == expected


@pytest.mark.parametrize(
    ("priority", "respond", "resolve"),
    [
        (Priority.P1, vn(5, 8, 30), vn(5, 12)),
        (Priority.P2, vn(5, 9), vn(5, 17, 30)),
        (Priority.P3, vn(5, 12), vn(7, 17, 30)),
        (Priority.P4, vn(5, 17, 30), vn(9, 17, 30)),
    ],
)
def test_initial_deadlines_follow_the_sla_table(
    priority: Priority, respond: datetime, resolve: datetime
) -> None:
    assert sla.initial_deadlines(vn(5, 8), priority) == (respond, resolve)


def test_pause_over_a_weekend_counts_working_hours_only() -> None:
    due, paused = sla.shifted_by_pause(vn(12, 10), vn(9, 16), vn(12, 9))

    assert paused == hours(2.5)
    assert due == vn(12, 12, 30)


def test_overdue_only_after_the_deadline() -> None:
    assert not sla.is_overdue(vn(5, 10), vn(5, 10))
    assert sla.is_overdue(vn(5, 10), vn(5, 10) + timedelta(seconds=1))
