"""FR-INT-05..07, 09, 12: what a technician does over there arrives here once, through the same
rules as work done here, and nothing gets lost on the way."""

from collections.abc import Callable
from datetime import timedelta

import pytest
from fake_sink import FakeSink
from identity_rows import add_challenge
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session
from sync_rows import SyncWorld, build_sync_world, file_ticket, move, sync_of

from helpdesk.core.db import make_session_factory
from helpdesk.core.integrations import Assignee, ExternalAccount
from helpdesk.core.security import hmac_code
from helpdesk.models.audit import AuditLog
from helpdesk.models.enums import Priority, TicketEventType, TicketStatus
from helpdesk.models.integration import TicketSyncConflict
from helpdesk.models.itsm import Ticket, TicketEvent
from helpdesk.models.org import Account
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.context import build_portal_context
from helpdesk.services.desk import ticket_lifecycle, ticket_reply
from helpdesk.services.integration.cycle import sync_tickets
from helpdesk.services.tickets import sla, transitions

pytestmark = pytest.mark.db

S = TicketStatus
SECRET = "k" * 32


class Died(BaseException):
    """The process is gone: nothing may catch it and record anything."""


class Desk:
    def __init__(self, engine: Engine, session: Session, world: SyncWorld) -> None:
        self.factory = make_session_factory(engine)
        self.session = session
        self.world = world
        self.clock = world.clock
        self.sink = FakeSink(world.clock)
        self.sink.people[world.person_code] = "77"
        self.policy = PolicyEngine(world.clock)

    def cycle(self, after: timedelta = timedelta(seconds=30)) -> None:
        self.clock.advance(after)
        self.session.commit()
        sync_tickets(self.factory, self.clock, self.sink, self.policy, lambda: None)

    def filed(
        self, *path: TicketStatus, subject: str = "Không vào được mạng"
    ) -> tuple[Ticket, str]:
        """A ticket moved along ``path`` and then copied; with its external id."""
        ticket = file_ticket(self.session, self.world, subject=subject)
        move(self.session, self.world, ticket, *path)
        self.cycle()
        return ticket, self.sink.id_of(ticket.number)

    def reload(self, ticket: Ticket) -> Ticket:
        self.session.rollback()
        self.session.refresh(ticket)
        return ticket

    def events(self, ticket: Ticket, kind: TicketEventType) -> list[dict]:
        self.session.rollback()
        return list(
            self.session.scalars(
                select(TicketEvent.payload)
                .where(TicketEvent.ticket_id == ticket.id, TicketEvent.event_type == kind.value)
                .order_by(TicketEvent.id)
            )
        )

    def conflicts(self, ticket: Ticket) -> list[str]:
        self.session.rollback()
        return list(
            self.session.scalars(
                select(TicketSyncConflict.kind)
                .where(TicketSyncConflict.ticket_id == ticket.id)
                .order_by(TicketSyncConflict.id)
            )
        )

    def as_requester(self):
        return build_portal_context(
            self.session,
            self.world.company.alice.id,
            policy_mode="enforce",
            request_id="test",
        )

    def reopen(self, ticket: Ticket) -> None:
        result = ticket_lifecycle.reopen_ticket(
            self.session,
            self.as_requester(),
            ticket.number,
            "vẫn lỗi",
            policy=self.policy,
            clock=self.clock,
        )
        assert result.ok
        self.session.commit()

    def reply(self, ticket: Ticket, text: str) -> None:
        result = ticket_reply.reply_to_ticket(
            self.session,
            self.as_requester(),
            ticket.number,
            text,
            policy=self.policy,
            clock=self.clock,
            secret=SECRET,
        )
        assert result.ok
        self.session.commit()

    def counts(self) -> tuple[int, int, list]:
        self.session.rollback()
        events = self.session.scalar(select(func.count()).select_from(TicketEvent))
        audits = self.session.scalar(select(func.count()).select_from(AuditLog))
        stamps = self.session.execute(select(Ticket.id, Ticket.updated_at).order_by(Ticket.id))
        return events or 0, audits or 0, [tuple(row) for row in stamps]


@pytest.fixture
def world(owner_session: Session) -> SyncWorld:
    return build_sync_world(owner_session)


@pytest.fixture
def desk(app_engine: Engine, owner_session: Session, world: SyncWorld) -> Desk:
    return Desk(app_engine, owner_session, world)


_PATHS: dict[TicketStatus, tuple[TicketStatus, ...]] = {
    S.NEW: (),
    S.TRIAGED: (S.TRIAGED,),
    S.IN_PROGRESS: (S.TRIAGED, S.IN_PROGRESS),
    S.PENDING_USER: (S.TRIAGED, S.IN_PROGRESS, S.PENDING_USER),
    S.PENDING_APPROVAL: (),
    S.RESOLVED: (S.TRIAGED, S.IN_PROGRESS, S.RESOLVED),
    S.CLOSED: (S.TRIAGED, S.IN_PROGRESS, S.RESOLVED, S.CLOSED),
    S.REJECTED: (S.REJECTED,),
    S.CANCELLED: (S.CANCELLED,),
}
_REMOTE = ("new", "working", "waiting", "solved", "closed")


def _ended(status: TicketStatus) -> tuple:
    held = (status, "changed_after_end", "conflict")
    return (held, held, held, held, (status, None, "synced"))


def _same(status: TicketStatus) -> tuple:
    return (status, None, "synced")


# For each status here, and each status set over there (in the order of ``_REMOTE``): the status
# here afterwards, the conflict recorded and the state of the copy.
_TABLE: dict[TicketStatus, tuple] = {
    S.NEW: (
        _same(S.NEW),
        _same(S.IN_PROGRESS),
        _same(S.PENDING_USER),
        _same(S.RESOLVED),
        _same(S.CLOSED),
    ),
    S.TRIAGED: (
        _same(S.TRIAGED),
        _same(S.TRIAGED),
        _same(S.PENDING_USER),
        _same(S.RESOLVED),
        _same(S.CLOSED),
    ),
    S.IN_PROGRESS: (
        _same(S.IN_PROGRESS),
        _same(S.IN_PROGRESS),
        _same(S.PENDING_USER),
        _same(S.RESOLVED),
        _same(S.CLOSED),
    ),
    S.PENDING_USER: (
        _same(S.PENDING_USER),
        _same(S.IN_PROGRESS),
        _same(S.PENDING_USER),
        _same(S.RESOLVED),
        _same(S.CLOSED),
    ),
    S.PENDING_APPROVAL: (
        (S.PENDING_APPROVAL, "waiting_for_approval", "synced"),
        (S.PENDING_APPROVAL, "waiting_for_approval", "synced"),
        _same(S.PENDING_APPROVAL),
        (S.PENDING_APPROVAL, "waiting_for_approval", "synced"),
        (S.PENDING_APPROVAL, "closed_before_decision", "conflict"),
    ),
    S.RESOLVED: (
        _same(S.RESOLVED),
        _same(S.IN_PROGRESS),
        _same(S.PENDING_USER),
        _same(S.RESOLVED),
        _same(S.CLOSED),
    ),
    S.CLOSED: _ended(S.CLOSED),
    S.REJECTED: _ended(S.REJECTED),
    S.CANCELLED: _ended(S.CANCELLED),
}


@pytest.mark.parametrize("core", list(_TABLE))
@pytest.mark.parametrize("remote", _REMOTE)
def test_every_status_here_against_every_status_over_there(
    desk: Desk, core: TicketStatus, remote: str
) -> None:
    ticket = (
        file_ticket(desk.session, desk.world, S.PENDING_APPROVAL)
        if core in (S.PENDING_APPROVAL, S.REJECTED)
        else file_ticket(desk.session, desk.world)
    )
    move(desk.session, desk.world, ticket, *_PATHS[core])
    desk.cycle()
    external_id = desk.sink.id_of(ticket.number)
    before = desk.sink.tickets[external_id].fields["status"]

    desk.sink.tech_set(external_id, status=remote)
    desk.cycle()

    status, conflict, state = _TABLE[core][_REMOTE.index(remote)]
    assert desk.reload(ticket).status == status.value
    assert desk.conflicts(ticket) == ([conflict] if conflict else [])
    assert sync_of(desk.session, ticket).state == state
    steps = desk.events(ticket, TicketEventType.STATUS_CHANGED)
    for step in steps:
        assert S(step["to"]) in transitions.TRANSITIONS[S(step["from"])]
    # Where this side is right, the copy is put back.
    if conflict == "waiting_for_approval":
        assert desk.sink.tickets[external_id].fields["status"] == before
    # Another cycle finds nothing more to do.
    desk.cycle()
    assert desk.reload(ticket).status == status.value
    assert desk.conflicts(ticket) == ([conflict] if conflict else [])


def test_a_cancel_here_beats_a_status_set_over_there_meanwhile(desk: Desk) -> None:
    ticket, external_id = desk.filed()
    desk.sink.tech_set(external_id, status="working")
    move(desk.session, desk.world, ticket, S.CANCELLED)

    desk.cycle()

    assert desk.reload(ticket).status == "cancelled"
    assert desk.sink.tickets[external_id].fields["status"] == "closed"
    assert desk.conflicts(ticket) == ["ended_here_wins"]
    assert sync_of(desk.session, ticket).state == "synced"


@pytest.mark.parametrize("reopened_later", [True, False])
def test_a_reopen_stands_only_when_it_is_later_than_the_solution(
    desk: Desk, reopened_later: bool
) -> None:
    ticket, external_id = desk.filed(S.TRIAGED, S.IN_PROGRESS)

    def solve_over_there() -> None:
        desk.clock.advance(timedelta(minutes=1))
        desk.sink.tech_set(external_id, status="solved")

    if reopened_later:
        solve_over_there()
    desk.clock.advance(timedelta(minutes=1))
    move(desk.session, desk.world, ticket, S.RESOLVED)
    desk.reopen(ticket)
    if not reopened_later:
        solve_over_there()

    desk.cycle()

    status, copy = ("triaged", "working") if reopened_later else ("resolved", "solved")
    assert desk.reload(ticket).status == status
    assert desk.sink.tickets[external_id].fields["status"] == copy
    expected = "reopened_here_wins" if reopened_later else "both_changed"
    assert desk.conflicts(ticket) == [expected]


def test_a_technician_who_reopens_takes_the_normal_way_back(desk: Desk) -> None:
    ticket, external_id = desk.filed(S.TRIAGED, S.IN_PROGRESS, S.RESOLVED)

    desk.sink.tech_set(external_id, status="working")
    desk.cycle()

    ticket = desk.reload(ticket)
    assert (ticket.status, ticket.reopen_count, ticket.resolved_at) == ("in_progress", 1, None)
    assert len(desk.events(ticket, TicketEventType.REOPENED)) == 1


def test_an_external_change_is_audited_and_marked_with_its_source(desk: Desk) -> None:
    ticket, external_id = desk.filed()

    desk.sink.tech_set(external_id, status="working")
    desk.cycle()

    steps = desk.events(ticket, TicketEventType.STATUS_CHANGED)
    assert [step["source"] for step in steps] == ["external_desk"] * 2
    desk.session.rollback()
    row = desk.session.scalars(
        select(AuditLog).where(AuditLog.action == "integration.apply_change")
    ).one()
    assert (row.channel, row.outcome, row.ticket_id) == ("system", "success", ticket.id)
    assert row.details["status_to"] == "in_progress"


@pytest.mark.parametrize("paused", [timedelta(0), timedelta(hours=2)])
def test_a_new_priority_moves_the_deadlines(desk: Desk, paused: timedelta) -> None:
    ticket, external_id = desk.filed(S.TRIAGED, S.IN_PROGRESS)
    if paused:
        move(desk.session, desk.world, ticket, S.PENDING_USER)
        desk.clock.advance(paused)
        move(desk.session, desk.world, ticket, S.IN_PROGRESS)
        desk.cycle()
    paused_seconds = desk.reload(ticket).sla_paused_seconds

    desk.sink.tech_set(external_id, priority="P1")
    desk.cycle()

    ticket = desk.reload(ticket)
    response, resolve = sla.initial_deadlines(ticket.created_at, Priority.P1)
    assert ticket.priority == "P1"
    assert ticket.sla_response_due == response
    assert ticket.sla_resolve_due == sla.add_working_time(
        resolve, timedelta(seconds=paused_seconds)
    )
    assert [e["to"] for e in desk.events(ticket, TicketEventType.PRIORITY_CHANGED)] == ["P1"]


def test_the_priority_over_there_is_not_written_over_by_later_changes_here(desk: Desk) -> None:
    ticket, external_id = desk.filed(S.TRIAGED)
    desk.sink.tech_set(external_id, priority="P2")
    move(desk.session, desk.world, ticket, S.IN_PROGRESS, S.PENDING_USER)

    desk.cycle()
    desk.cycle()

    assert desk.reload(ticket).priority == "P2"
    assert desk.sink.tickets[external_id].fields["priority"] == "P2"


@pytest.mark.parametrize(
    ("registration", "matched"), [(None, True), ("own", True), ("KHAC", False)]
)
def test_the_assignee_is_matched_to_it_staff_or_kept_by_name(
    desk: Desk, registration: str | None, matched: bool
) -> None:
    carol = desk.world.company.carol
    username = "carol.it"
    desk.session.add(
        Account(employee_id=carol.id, username=username, password_hash="x", status="active")
    )
    desk.session.commit()
    code = carol.code if registration == "own" else registration
    desk.sink.accounts["4"] = ExternalAccount(username.upper(), code)
    ticket, external_id = desk.filed()

    desk.sink.tech_assign(external_id, Assignee("4", "Kỹ thuật viên"))
    desk.cycle()

    ticket = desk.reload(ticket)
    assert ticket.assignee_id == (carol.id if matched else None)
    assert sync_of(desk.session, ticket).seen["assignee_name"] == "Kỹ thuật viên"
    (event,) = desk.events(ticket, TicketEventType.ASSIGNED)
    assert ("external_assignee" in event) is not matched

    desk.sink.tech_assign(external_id)
    desk.cycle()
    assert desk.reload(ticket).assignee_id is None


def test_an_employee_who_is_not_it_staff_is_never_the_assignee(desk: Desk) -> None:
    username = desk.session.scalars(
        select(Account.username).where(Account.employee_id == desk.world.company.alice.id)
    ).one()
    desk.sink.accounts["5"] = ExternalAccount(username, None)
    ticket, external_id = desk.filed()

    desk.sink.tech_assign(external_id, Assignee("5", "An"))
    desk.cycle()

    assert desk.reload(ticket).assignee_id is None


def test_it_staff_who_left_are_not_the_assignee(desk: Desk) -> None:
    carol = desk.world.company.carol
    desk.session.add(
        Account(employee_id=carol.id, username="carol.it", password_hash="x", status="active")
    )
    carol.employment_status = "terminated"
    desk.session.commit()
    desk.sink.accounts["4"] = ExternalAccount("carol.it", None)
    ticket, external_id = desk.filed()

    desk.sink.tech_assign(external_id, Assignee("4", "Kỹ thuật viên"))
    desk.cycle()

    assert desk.reload(ticket).assignee_id is None


def test_a_live_code_in_a_reply_is_hidden_on_a_ticket_without_a_conversation(desk: Desk) -> None:
    ticket, external_id = desk.filed()
    challenge = add_challenge(
        desk.session,
        conversation_id=ticket.conversation_id,
        employee_id=desk.world.company.alice.id,
        expires_at=desk.clock.now() + timedelta(minutes=5),
    )
    challenge.code_hash = hmac_code(SECRET, "483920", challenge.id, challenge.conversation_id)
    ticket.conversation_id = None
    desk.session.commit()

    desk.reply(ticket, "mã của tôi 483920")
    desk.cycle()

    (note,) = desk.sink.tickets[external_id].notes.values()
    assert note.text == "mã của tôi [đã ẩn]"


def test_a_public_comment_is_copied_once_and_a_quoted_mark_stays_a_comment(desk: Desk) -> None:
    ticket, external_id = desk.filed()
    desk.sink.tech_comment(external_id, "Bạn khởi động lại máy giúp mình.")
    desk.sink.tech_comment(external_id, "ghi chú riêng", public=False)
    # The mark of another ticket of ours is not ours to believe here.
    desk.sink.tech_comment(external_id, "trích lại", own_mark=("INC-999999", 1))

    desk.cycle()
    desk.sink.tech_comment(external_id, "Xong chưa?")
    desk.cycle(timedelta(hours=2))

    texts = [e["text"] for e in desk.events(ticket, TicketEventType.EXTERNAL_COMMENT)]
    assert texts == ["Bạn khởi động lại máy giúp mình.", "trích lại", "Xong chưa?"]
    assert desk.events(ticket, TicketEventType.COMMENT) == []


def test_a_reply_reaches_the_other_side_once_and_does_not_come_back(desk: Desk) -> None:
    ticket, external_id = desk.filed(S.TRIAGED, S.IN_PROGRESS, S.PENDING_USER)
    desk.reply(ticket, "Đã thử, vẫn lỗi. mật khẩu là abc12345xyz")
    died: list[str] = []

    def die_after_sending(operation: str, key: str, phase: str) -> None:
        if operation == "add_note" and phase == "after" and not died:
            died.append(key)
            raise Died

    desk.sink.hook = die_after_sending
    with pytest.raises(Died):
        desk.cycle()
    desk.cycle()
    desk.cycle()

    copy = desk.sink.tickets[external_id]
    (note,) = copy.notes.values()
    assert note.text == "Đã thử, vẫn lỗi. mật khẩu là [đã ẩn]"
    assert copy.fields["status"] == "working"
    assert desk.reload(ticket).status == "in_progress"
    assert desk.events(ticket, TicketEventType.EXTERNAL_COMMENT) == []
    assert died


def test_quiet_cycles_write_nothing_anywhere(desk: Desk) -> None:
    ticket, external_id = desk.filed()
    desk.sink.accounts["4"] = ExternalAccount("nobody", None)
    desk.sink.tech_assign(external_id, Assignee("4", "KTV"))
    desk.sink.tech_set(external_id, status="working", priority="P2")
    desk.sink.tech_comment(external_id, "đang xem")
    desk.filed(S.TRIAGED, S.IN_PROGRESS, S.RESOLVED, subject="khác")
    desk.cycle()
    before = desk.counts()
    desk.sink.calls.clear()

    for _ in range(10):
        desk.cycle(timedelta(minutes=20))

    assert desk.sink.writes() == []
    assert desk.counts() == before
    assert sync_of(desk.session, ticket).state == "synced"


def test_what_happened_while_the_worker_was_down_all_arrives(desk: Desk) -> None:
    tickets = [desk.filed(subject=f"t{n}") for n in range(5)]
    desk.clock.advance(timedelta(minutes=5))
    for _, external_id in tickets[:3]:
        desk.sink.tech_set(external_id, status="working")
        desk.clock.advance(timedelta(minutes=10))

    desk.cycle(timedelta(hours=1))

    assert [desk.reload(t).status for t, _ in tickets] == ["in_progress"] * 3 + ["new"] * 2


def test_two_changes_in_the_same_second_are_both_seen(desk: Desk) -> None:
    first, first_id = desk.filed(subject="một")
    second, second_id = desk.filed(subject="hai")
    desk.sink.tech_set(first_id, status="working")
    at_that_second = desk.clock.now()
    desk.cycle(timedelta(0))

    assert desk.clock.now() == at_that_second
    desk.sink.tech_set(second_id, status="working")
    desk.cycle()

    assert [desk.reload(t).status for t in (first, second)] == ["in_progress"] * 2


def test_one_unreadable_ticket_neither_blocks_others_nor_loses_its_change(desk: Desk) -> None:
    broken, broken_id = desk.filed(subject="hỏng")
    fine, fine_id = desk.filed(subject="lành")
    desk.cycle()
    desk.sink.tech_set(broken_id, status="working")
    desk.sink.tech_set(fine_id, status="working")
    desk.sink.unreadable = {broken_id}

    desk.cycle()
    assert [desk.reload(t).status for t in (broken, fine)] == ["new", "in_progress"]
    assert sync_of(desk.session, broken).pull_error
    # The cursor has moved past the change by now.
    desk.clock.advance(timedelta(minutes=10))
    desk.sink.tech_set(fine_id, status="waiting")
    # Still well before the hourly look at every open ticket.
    desk.cycle()
    desk.sink.unreadable = set()
    desk.cycle()

    assert desk.reload(broken).status == "in_progress"
    assert sync_of(desk.session, broken).pull_error is None


def test_a_failed_read_sends_nothing(desk: Desk) -> None:
    ticket, _ = desk.filed()
    move(desk.session, desk.world, ticket, S.TRIAGED)

    def fail(operation: str, key: str, phase: str) -> None:
        if operation == "changes":
            raise Died

    desk.sink.hook = fail
    desk.sink.calls.clear()
    with pytest.raises(Died):
        desk.cycle()

    assert desk.sink.writes() == []


def test_a_ticket_made_over_there_is_ignored(desk: Desk) -> None:
    desk.filed()
    desk.sink.create({"reference": "TU-TAO", "title": "x", "status": "working", "priority": "P1"})
    before = desk.counts()

    desk.cycle()

    assert desk.counts() == before


@pytest.mark.parametrize("purge", [False, True])
def test_a_ticket_removed_over_there_is_kept_here(desk: Desk, purge: bool) -> None:
    ticket, external_id = desk.filed(S.TRIAGED)
    desk.sink.tech_delete(external_id, purge=purge)
    desk.sink.calls.clear()

    desk.cycle(timedelta(hours=2))
    desk.cycle(timedelta(hours=2))

    assert desk.reload(ticket).status == "triaged"
    assert desk.conflicts(ticket) == ["deleted_over_there"]
    assert sync_of(desk.session, ticket).state == "conflict"
    assert desk.sink.writes() == []


def test_a_changed_reference_is_written_back_and_other_fields_are_not_taken(desk: Desk) -> None:
    ticket, external_id = desk.filed(subject="Tiêu đề gốc")
    desk.sink.tech_set(external_id, reference="SUA-TAY", title="Tiêu đề khác", body="khác")

    desk.cycle()

    assert desk.sink.tickets[external_id].fields["reference"] == ticket.number
    assert desk.reload(ticket).subject == "Tiêu đề gốc"


def _busy_desk(desk: Desk) -> list[Ticket]:
    desk.sink.accounts["4"] = ExternalAccount("nobody", None)
    tickets = []
    changes: list[Callable[[str], object]] = [
        lambda i: desk.sink.tech_set(i, status="solved"),
        lambda i: desk.sink.tech_set(i, priority="P1", status="waiting"),
        lambda i: desk.sink.tech_assign(i, Assignee("4", "KTV")),
        lambda i: desk.sink.tech_comment(i, "bình luận"),
    ]
    filed = [desk.filed(subject=f"t{n}") for n in range(len(changes))]
    for change, (ticket, external_id) in zip(changes, filed, strict=True):
        change(external_id)
        tickets.append(ticket)
    return tickets


def test_dying_at_every_external_call_of_the_way_back_changes_each_thing_once(desk: Desk) -> None:
    tickets = _busy_desk(desk)
    died: set[tuple[str, str, str]] = set()

    def die_once_at_each_point(operation: str, key: str, phase: str) -> None:
        if (operation, key, phase) not in died:
            died.add((operation, key, phase))
            raise Died

    desk.sink.hook = die_once_at_each_point
    for _ in range(300):
        try:
            desk.cycle()
            break
        except Died:
            continue
    else:
        pytest.fail("never finished")

    assert {"changes", "comments", "account"} <= {operation for operation, _, _ in died}
    solved, urgent, assigned, commented = (desk.reload(t) for t in tickets)
    assert (solved.status, urgent.status, urgent.priority) == ("resolved", "pending_user", "P1")
    assert len(desk.events(urgent, TicketEventType.PRIORITY_CHANGED)) == 1
    assert len(desk.events(assigned, TicketEventType.ASSIGNED)) == 1
    assert len(desk.events(commented, TicketEventType.EXTERNAL_COMMENT)) == 1
    assert len(desk.events(solved, TicketEventType.STATUS_CHANGED)) == 3


def test_what_was_being_sent_when_the_worker_died_is_not_taken_for_theirs(desk: Desk) -> None:
    ticket, external_id = desk.filed(S.TRIAGED, S.IN_PROGRESS)
    move(desk.session, desk.world, ticket, S.PENDING_USER)

    def die_after_update(operation: str, key: str, phase: str) -> None:
        if operation == "update" and phase == "after":
            raise Died

    desk.sink.hook = die_after_update
    with pytest.raises(Died):
        desk.cycle()
    desk.sink.hook = lambda operation, key, phase: None
    move(desk.session, desk.world, ticket, S.IN_PROGRESS)
    desk.cycle()

    assert desk.reload(ticket).status == "in_progress"
    assert desk.conflicts(ticket) == []
    assert desk.sink.tickets[external_id].fields["status"] == "working"


def test_a_change_stamped_a_little_before_the_newest_one_is_not_missed(desk: Desk) -> None:
    _first, first_id = desk.filed(subject="một")
    second, second_id = desk.filed(subject="hai")
    desk.sink.tech_set(first_id, status="working")
    desk.cycle()
    # Committed late over there: its time lies before what was already read.
    desk.sink.tech_set(second_id, status="working")
    late = desk.sink.tickets[first_id].modified_at - timedelta(seconds=90)
    desk.sink.tickets[second_id].modified_at = late

    desk.cycle()

    assert desk.reload(second).status == "in_progress"
