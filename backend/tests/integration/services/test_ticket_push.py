"""FR-INT-01..04, 10, 13: the tickets are copied once each, whatever goes wrong on the way."""

from collections import Counter
from collections.abc import Callable
from dataclasses import fields
from datetime import timedelta

import pytest
from fake_sink import STATUS_OF, FakeSink
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session
from sync_rows import SyncWorld, build_sync_world, file_ticket, move, requester_ctx, sync_of
from ticket_rows import agent_ctx

from helpdesk.core.db import make_session_factory
from helpdesk.core.errors import DomainError
from helpdesk.core.integrations import (
    NoteKind,
    OutboundTicket,
    Requester,
    SinkDataError,
    TemporarySinkError,
    UnreachableSinkError,
)
from helpdesk.models.enums import TicketEventType, TicketStatus
from helpdesk.models.integration import TicketCommentSync, WorkerJobState
from helpdesk.models.itsm import ApprovalRequest, Ticket
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.context import build_portal_context
from helpdesk.services.desk import desk_actions, ticket_lifecycle
from helpdesk.services.integration.cycle import JOB_NAME, recorded_run
from helpdesk.services.integration.push import push_tickets
from helpdesk.services.requests.approvals import WITHDRAWN_NOTE
from helpdesk.services.tickets import history
from helpdesk.worker import WorkerLockLostError

pytestmark = pytest.mark.db

S = TicketStatus


class Died(BaseException):
    """The process is gone: nothing may catch it and record anything."""


class Sync:
    def __init__(self, engine: Engine, world: SyncWorld) -> None:
        self.engine = engine
        self.world = world
        self.sink = FakeSink(world.clock)
        self.sink.people[world.person_code] = "77"
        self.factory = make_session_factory(engine)
        self.lock_held = True

    def ensure_lock(self) -> None:
        if not self.lock_held:
            raise WorkerLockLostError

    def run(self) -> None:
        with recorded_run(self.factory, self.world.clock):
            self.sink.begin_cycle()
            push_tickets(self.factory, self.world.clock, self.sink, self.ensure_lock)

    def later(self, delta: timedelta = timedelta(hours=2)) -> None:
        self.world.clock.advance(delta)

    def job_error(self) -> str | None:
        with self.factory() as session:
            return session.scalars(
                select(WorkerJobState.error).where(WorkerJobState.name == JOB_NAME)
            ).one()


@pytest.fixture
def world(owner_session: Session) -> SyncWorld:
    return build_sync_world(owner_session)


@pytest.fixture
def sync(app_engine: Engine, world: SyncWorld) -> Sync:
    return Sync(app_engine, world)


def _fail(operation: str, key: str, error: Exception) -> Callable[[str, str, str], None]:
    def hook(found_operation: str, found_key: str, phase: str) -> None:
        if phase == "before" and found_operation == operation and found_key == key:
            raise error

    return hook


def _every_state(session: Session, world: SyncWorld) -> dict[str, Ticket]:
    """One ticket per way a ticket can look when it is first copied."""
    tickets = {
        name: file_ticket(session, world, subject=name)
        for name in ("new", "in_progress", "resolved", "closed", "cancelled")
    }
    move(session, world, tickets["in_progress"], S.TRIAGED, S.IN_PROGRESS)
    move(session, world, tickets["resolved"], S.TRIAGED, S.IN_PROGRESS, S.RESOLVED)
    move(session, world, tickets["closed"], S.TRIAGED, S.IN_PROGRESS, S.RESOLVED, S.CLOSED)
    move(session, world, tickets["cancelled"], S.CANCELLED)
    tickets["waiting"] = file_ticket(session, world, S.PENDING_APPROVAL, subject="waiting")
    tickets["rejected"] = file_ticket(session, world, S.PENDING_APPROVAL, subject="rejected")
    move(session, world, tickets["rejected"], S.REJECTED)
    tickets["approved"] = file_ticket(session, world, S.PENDING_APPROVAL, subject="approved")
    move(session, world, tickets["approved"], S.TRIAGED)
    anonymous = agent_ctx(world.conversation_id)
    tickets["anonymous"] = file_ticket(session, world, ctx=anonymous, subject="anonymous")
    return tickets


_EXPECTED_NOTES = {
    "cancelled": [NoteKind.CANCELLED_BY_SYSTEM],
    "waiting": [NoteKind.AWAITING_APPROVAL],
    "rejected": [NoteKind.REJECTED],
    "approved": [NoteKind.APPROVED],
}


def _assert_copied(sync: Sync, tickets: dict[str, Ticket]) -> None:
    assert len(sync.sink.tickets) == len(tickets)
    for name, ticket in tickets.items():
        (copy,) = sync.sink.by_reference(ticket.number)
        assert copy.fields["status"] == STATUS_OF[ticket.status], name
        assert copy.fields["title"] == ticket.subject
        assert copy.requesters == (set() if name == "anonymous" else {"77"}), name
        kinds = [note.kind for note in copy.notes.values()]
        assert kinds == _EXPECTED_NOTES.get(name, []), name


_CANCELLATIONS = {
    "requester": NoteKind.CANCELLED_BY_REQUESTER,
    "it": NoteKind.CANCELLED_BY_IT,
    "duplicate": NoteKind.CANCELLED_AS_DUPLICATE,
}


def test_every_ticket_is_copied_with_requester_notes_and_final_status(
    sync: Sync, owner_session: Session, world: SyncWorld
) -> None:
    tickets = _every_state(owner_session, world)
    open_transactions: list[int] = []
    sync.sink.hook = lambda *_: open_transactions.append(sync.engine.pool.checkedout())  # pyright: ignore[reportAttributeAccessIssue]

    sync.run()

    _assert_copied(sync, tickets)
    assert set(open_transactions) == {0}
    for ticket in tickets.values():
        row = sync_of(owner_session, ticket)
        assert (row.state, row.last_error, row.attempts) == ("synced", None, 0)
    links = owner_session.scalars(select(TicketCommentSync)).all()
    assert len(links) == 4
    assert sync.job_error() is None


def test_dying_before_and_after_every_external_call_leaves_no_duplicate_and_no_gap(
    sync: Sync, owner_session: Session, world: SyncWorld
) -> None:
    tickets = _every_state(owner_session, world)
    died: set[tuple[str, str, str]] = set()

    def die_once_at_each_point(operation: str, key: str, phase: str) -> None:
        if (operation, key, phase) not in died:
            died.add((operation, key, phase))
            raise Died

    sync.sink.hook = die_once_at_each_point
    for _ in range(500):
        try:
            sync.run()
            break
        except Died:
            sync.later()
    else:
        pytest.fail("never finished")

    written = {(operation, phase) for operation, _, phase in died}
    assert {(o, p) for o in ("create", "update", "add_requester", "add_note") for p in
            ("before", "after")} <= written  # fmt: skip
    _assert_copied(sync, tickets)
    assert all(sync_of(owner_session, t).state == "synced" for t in tickets.values())


def test_a_ticket_told_to_wait_is_told_when_it_is_approved(
    sync: Sync, owner_session: Session, world: SyncWorld
) -> None:
    ticket = file_ticket(owner_session, world, S.PENDING_APPROVAL)
    sync.run()
    move(owner_session, world, ticket, S.TRIAGED)
    sync.run()

    (copy,) = sync.sink.by_reference(ticket.number)
    kinds = [note.kind for note in copy.notes.values()]
    assert kinds == [NoteKind.AWAITING_APPROVAL, NoteKind.APPROVED]


def test_the_note_on_a_cancelled_ticket_says_who_ended_it(
    sync: Sync, owner_session: Session, world: SyncWorld
) -> None:
    tickets = {name: file_ticket(owner_session, world, subject=name) for name in _CANCELLATIONS}
    tickets["parent"] = file_ticket(owner_session, world, subject="parent")
    withdrawn = file_ticket(owner_session, world, S.PENDING_APPROVAL, subject="withdrawn")
    owner_session.add(
        ApprovalRequest(
            number="APR-000001",
            ticket_id=withdrawn.id,
            requester_id=world.company.alice.id,
            approver_id=world.company.carol.id,
            action_type="grant_access",
            action_params={},
            action_hash="h",
            justification="x",
            status="expired",
            decision_note=WITHDRAWN_NOTE,
            expires_at=world.clock.now(),
            created_at=world.clock.now(),
        )
    )
    move(owner_session, world, withdrawn, S.CANCELLED, ctx=agent_ctx(None))
    policy = PolicyEngine(world.clock)

    def as_person(employee_id: int) -> ActionContext:
        return build_portal_context(
            owner_session, employee_id, policy_mode="enforce", request_id="test"
        )

    cancelled = ticket_lifecycle.cancel_ticket(
        owner_session,
        as_person(world.company.alice.id),
        tickets["requester"].number,
        policy=policy,
        clock=world.clock,
    )
    by_it = desk_actions.change_ticket_status(
        owner_session,
        as_person(world.company.carol.id),
        tickets["it"].number,
        S.CANCELLED,
        note="GHICHU riêng",
        policy=policy,
        clock=world.clock,
    )
    duplicate = desk_actions.link_duplicate(
        owner_session,
        as_person(world.company.carol.id),
        tickets["duplicate"].number,
        tickets["parent"].number,
        policy=policy,
        clock=world.clock,
    )
    owner_session.commit()
    assert cancelled.ok and by_it.ok and duplicate.ok

    sync.run()

    def kinds(ticket: Ticket) -> list[NoteKind]:
        (copy,) = sync.sink.by_reference(ticket.number)
        return [note.kind for note in copy.notes.values()]

    for name, kind in _CANCELLATIONS.items():
        assert kinds(tickets[name]) == [kind], name
    assert kinds(withdrawn)[-1] is NoteKind.CANCELLED_BY_REQUESTER
    assert "GHICHU" not in repr(sync.sink.sent) + repr(sync.sink.tickets)


def test_a_user_found_after_the_ticket_closed_is_not_attached(
    sync: Sync, owner_session: Session, world: SyncWorld
) -> None:
    ticket = file_ticket(owner_session, world)
    move(owner_session, world, ticket, S.CANCELLED)
    del sync.sink.people[world.person_code]
    sync.run()
    sync.sink.people[world.person_code] = "77"
    sync.sink.calls.clear()

    sync.later()
    sync.run()

    assert sync.sink.writes() == []
    assert sync_of(owner_session, ticket).state == "synced"


def test_nothing_is_written_when_nothing_changed(
    sync: Sync, owner_session: Session, world: SyncWorld
) -> None:
    tickets = _every_state(owner_session, world)
    sync.run()
    sync.sink.calls.clear()

    sync.later()
    sync.run()

    assert [call[0] for call in sync.sink.calls] == ["begin_cycle"]

    # A change that alters no field sent out reads the ticket and writes nothing.
    ticket = tickets["in_progress"]
    history.add_event(
        owner_session,
        requester_ctx(world),
        ticket,
        TicketEventType.COMMENT,
        world.clock.now(),
        {"text": "ghi chú nội bộ"},
    )
    owner_session.commit()
    sync.run()

    assert sync.sink.writes() == []
    assert sync_of(owner_session, ticket).state == "synced"


def test_only_what_changed_here_is_sent_and_the_reference_is_restored(
    sync: Sync, owner_session: Session, world: SyncWorld
) -> None:
    ticket = file_ticket(owner_session, world)
    sync.run()
    ((external_id, copy),) = sync.sink.tickets.items()
    # IT changes the priority and the reference over there.
    copy.fields.update(priority="P1-over-there", reference="SUA-TAY")
    sync.sink.calls.clear()

    move(owner_session, world, ticket, S.TRIAGED)
    sync.run()

    assert sync.sink.writes() == [
        ("update", external_id, {"status": "working", "reference": ticket.number})
    ]
    assert copy.fields["priority"] == "P1-over-there"
    assert len(sync.sink.tickets) == 1


def test_one_refused_ticket_does_not_stop_twenty_others(
    sync: Sync, owner_session: Session, world: SyncWorld
) -> None:
    tickets = [file_ticket(owner_session, world) for _ in range(20)]
    broken = tickets[9]
    sync.sink.hook = _fail("create", broken.number, SinkDataError("GLPI từ chối"))

    sync.run()

    assert len(sync.sink.tickets) == 19
    row = sync_of(owner_session, broken)
    assert (row.state, row.last_error, row.attempts) == ("failed", "GLPI từ chối", 1)
    assert sync.job_error() is None

    # Left alone until it changes.
    sync.sink.hook = lambda *_: None
    sync.later()
    sync.run()
    assert len(sync.sink.tickets) == 19

    move(owner_session, world, broken, S.TRIAGED)
    sync.run()
    assert len(sync.sink.tickets) == 20
    assert sync_of(owner_session, broken).state == "synced"


@pytest.mark.parametrize(
    ("error", "reported"),
    [(AttributeError("x"), "AttributeError"), (DomainError("odd", "Dữ liệu lạ"), "Dữ liệu lạ")],
)
def test_a_defect_on_one_ticket_postpones_only_that_ticket(
    sync: Sync, owner_session: Session, world: SyncWorld, error: Exception, reported: str
) -> None:
    broken = file_ticket(owner_session, world, subject="broken")
    others = [file_ticket(owner_session, world, subject=f"other {i}") for i in range(3)]
    sync.sink.hook = _fail("create", broken.number, error)

    sync.run()

    assert all(len(sync.sink.by_reference(ticket.number)) == 1 for ticket in others)
    row = sync_of(owner_session, broken)
    assert (row.state, row.attempts, row.last_error) == ("pending", 1, reported)
    assert row.next_attempt_at is not None and row.next_attempt_at > world.clock.now()

    sync.sink.hook = lambda _operation, _key, _phase: None
    sync.later()
    sync.run()

    assert len(sync.sink.by_reference(broken.number)) == 1


def test_a_temporary_failure_waits_longer_each_time_and_at_least_thirty_seconds(
    sync: Sync, owner_session: Session, world: SyncWorld
) -> None:
    ticket = file_ticket(owner_session, world)
    sync.sink.hook = _fail("create", ticket.number, TemporarySinkError("quá hạn"))

    for attempt, wait in enumerate((30, 60, 120), start=1):
        sync.run()
        row = sync_of(owner_session, ticket)
        assert (row.state, row.attempts) == ("pending", attempt)
        assert row.next_attempt_at == world.clock.now() + timedelta(seconds=wait)
        sync.sink.calls.clear()
        sync.later(timedelta(seconds=wait - 1))
        sync.run()
        assert [call[0] for call in sync.sink.calls] == ["begin_cycle"]
        sync.later(timedelta(seconds=1))


def test_a_create_that_may_still_be_running_is_not_looked_for_at_once(
    sync: Sync, owner_session: Session, world: SyncWorld
) -> None:
    ticket = file_ticket(owner_session, world)

    def die(operation: str, _key: str, phase: str) -> None:
        if operation == "create" and phase == "before":
            raise Died

    sync.sink.hook = die
    with pytest.raises(Died):
        sync.run()
    sync.sink.hook = lambda *_: None
    sync.sink.calls.clear()
    sync.later(timedelta(seconds=29))
    sync.run()

    assert [call[0] for call in sync.sink.calls] == ["begin_cycle"]
    sync.later(timedelta(seconds=1))
    sync.run()
    assert len(sync.sink.by_reference(ticket.number)) == 1


@pytest.mark.parametrize("operation", ["begin_cycle", "find"])
def test_an_unreachable_system_stops_the_cycle_and_blames_no_ticket(
    sync: Sync, owner_session: Session, world: SyncWorld, operation: str
) -> None:
    tickets = [file_ticket(owner_session, world) for _ in range(3)]
    key = "" if operation == "begin_cycle" else tickets[0].number
    sync.sink.hook = _fail(operation, key, UnreachableSinkError("không kết nối được"))

    with pytest.raises(UnreachableSinkError):
        sync.run()

    assert sync.sink.tickets == {}
    assert sync.job_error() == "không kết nối được"
    owner_session.rollback()
    assert owner_session.execute(select(TicketCommentSync)).first() is None

    sync.sink.hook = lambda *_: None
    sync.run()
    assert len(sync.sink.tickets) == 3
    assert sync.job_error() is None
    assert {sync_of(owner_session, t).attempts for t in tickets} == {0}


def test_three_temporary_failures_in_a_row_stop_the_cycle(
    sync: Sync, owner_session: Session, world: SyncWorld
) -> None:
    for _ in range(5):
        file_ticket(owner_session, world)

    def time_out(operation: str, _key: str, phase: str) -> None:
        if operation == "find" and phase == "before":
            raise TemporarySinkError("quá hạn")

    finds: list[str] = []

    def count_and_time_out(operation: str, key: str, phase: str) -> None:
        if operation == "find" and phase == "before":
            finds.append(key)
        time_out(operation, key, phase)

    sync.sink.hook = count_and_time_out

    with pytest.raises(UnreachableSinkError):
        sync.run()

    assert len(finds) == 3


def _seed_copy(sync: Sync, ticket: Ticket, **changes: object) -> str:
    """A ticket that is already over there although this database does not know it."""
    ticket_id = sync.sink.create(
        {"reference": ticket.number, "title": ticket.subject, "status": "new"}
    )
    sync.sink.tickets[ticket_id].fields.update(changes)  # pyright: ignore[reportCallIssue, reportArgumentType]
    sync.sink.calls.clear()
    return ticket_id


def test_a_ticket_found_with_the_same_title_is_taken_over(
    sync: Sync, owner_session: Session, world: SyncWorld
) -> None:
    ticket = file_ticket(owner_session, world)
    ticket_id = _seed_copy(sync, ticket)

    sync.run()

    assert len(sync.sink.tickets) == 1
    assert sync_of(owner_session, ticket).external_id == ticket_id
    assert sync.sink.tickets[ticket_id].fields["body"] == ticket.description


@pytest.mark.parametrize("case", ["other title", "two copies", "deleted"])
def test_a_doubtful_match_is_a_conflict_and_nothing_is_overwritten(
    sync: Sync, owner_session: Session, world: SyncWorld, case: str
) -> None:
    ticket = file_ticket(owner_session, world)
    first = _seed_copy(
        sync, ticket, **({"title": "Của người khác"} if case == "other title" else {})
    )
    if case == "two copies":
        _seed_copy(sync, ticket)
    if case == "deleted":
        sync.sink.tickets[first].deleted = True

    sync.run()
    sync.later()
    move(owner_session, world, ticket, S.TRIAGED)
    sync.run()

    assert sync.sink.writes() == []
    assert sync_of(owner_session, ticket).state == "conflict"


@pytest.mark.parametrize("gone", ["deleted", "missing"])
def test_a_copy_that_can_no_longer_take_changes_is_a_conflict(
    sync: Sync, owner_session: Session, world: SyncWorld, gone: str
) -> None:
    ticket = file_ticket(owner_session, world)
    sync.run()
    ((external_id, copy),) = sync.sink.tickets.items()
    if gone == "deleted":
        copy.deleted = True
    else:
        del sync.sink.tickets[external_id]
    sync.sink.calls.clear()

    move(owner_session, world, ticket, S.TRIAGED)
    sync.run()

    assert sync.sink.writes() == []
    assert sync_of(owner_session, ticket).state == "conflict"


def test_a_status_changed_on_both_sides_is_left_for_the_next_read(
    sync: Sync, owner_session: Session, world: SyncWorld
) -> None:
    ticket = file_ticket(owner_session, world)
    sync.run()
    ((external_id, _),) = sync.sink.tickets.items()
    sync.sink.tech_set(external_id, status="closed")
    sync.sink.calls.clear()

    move(owner_session, world, ticket, S.TRIAGED)
    sync.run()

    row = sync_of(owner_session, ticket)
    assert sync.sink.writes() == []
    assert (row.state, row.checked_at) == ("pending", None)


def test_a_filter_the_server_ignores_does_not_lead_to_taking_another_ticket(
    sync: Sync, owner_session: Session, world: SyncWorld
) -> None:
    first = file_ticket(owner_session, world, subject="Cùng một tiêu đề")
    sync.run()
    second = file_ticket(owner_session, world, subject="Cùng một tiêu đề")
    sync.sink.unfiltered = True

    sync.run()

    assert [len(sync.sink.by_reference(t.number)) for t in (first, second)] == [1, 1]


def test_a_value_the_server_replaces_by_its_own_is_reported(
    sync: Sync, owner_session: Session, world: SyncWorld
) -> None:
    ticket = file_ticket(owner_session, world)
    sync.run()
    sync.sink.ignored_fields = {"status"}

    move(owner_session, world, ticket, S.TRIAGED)
    sync.run()

    row = sync_of(owner_session, ticket)
    assert row.state == "failed"
    assert "status" in (row.last_error or "")


@pytest.mark.parametrize("operation", ["create", "add_requester", "add_note"])
def test_nothing_new_is_created_once_the_lock_is_lost(
    sync: Sync, owner_session: Session, world: SyncWorld, operation: str
) -> None:
    file_ticket(owner_session, world, S.PENDING_APPROVAL)
    before = {"create": "find", "add_requester": "find_person", "add_note": "find_note"}

    def lose(found: str, _key: str, phase: str) -> None:
        if found == before[operation] and phase == "after":
            sync.lock_held = False

    sync.sink.hook = lose

    with pytest.raises(WorkerLockLostError):
        sync.run()

    assert operation not in Counter(call[0] for call in sync.sink.calls)


def test_a_requester_without_a_user_over_there_is_attached_later(
    sync: Sync, owner_session: Session, world: SyncWorld
) -> None:
    ticket = file_ticket(owner_session, world)
    del sync.sink.people[world.person_code]
    sync.run()

    assert sync_of(owner_session, ticket).state == "synced"
    sync.sink.people[world.person_code] = "77"
    sync.sink.calls.clear()
    sync.later(timedelta(minutes=59))
    sync.run()
    assert [call[0] for call in sync.sink.calls] == ["begin_cycle"]

    sync.later(timedelta(minutes=1))
    sync.run()

    assert [call[0] for call in sync.sink.writes()] == ["add_requester"]
    assert sync_of(owner_session, ticket).requester_attached


def test_only_the_allowed_data_leaves(sync: Sync, owner_session: Session, world: SyncWorld) -> None:
    ticket = file_ticket(owner_session, world, agent_summary="tóm tắt")
    history.add_event(
        owner_session,
        requester_ctx(world),
        ticket,
        TicketEventType.COMMENT,
        world.clock.now(),
        {"text": "BIMAT nội bộ"},
    )
    owner_session.commit()

    sync.run()

    assert [field.name for field in fields(OutboundTicket)] == [
        "reference",
        "subject",
        "description",
        "ai_summary",
        "type",
        "category",
        "subcategory",
        "priority",
        "status",
        "requester",
        "verification",
    ]
    assert [field.name for field in fields(Requester)] == ["code", "full_name", "username"]
    assert "BIMAT" not in repr(sync.sink.sent) + repr(sync.sink.tickets)
    assert not any(t.notes for t in sync.sink.tickets.values())
