"""FR-INT-14, INTEGRATION_SRS 6: the desk moves only when both sides agree on every open ticket,
and moving back and forth never copies a ticket twice."""

from collections.abc import Callable
from datetime import timedelta

import pytest
from fake_sink import FakeSink
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session
from sync_rows import SyncWorld, build_sync_world, file_ticket, move, sync_of
from typer.testing import CliRunner

from helpdesk import cli
from helpdesk.core.config import Settings, TicketDesk
from helpdesk.core.db import WorkerLock, make_engine, make_session_factory
from helpdesk.core.integrations import UnreachableSinkError
from helpdesk.models.audit import AuditLog
from helpdesk.models.enums import TicketStatus
from helpdesk.models.itsm import Ticket
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.integration.cycle import sync_tickets
from helpdesk.services.integration.switch import DeskSwitch, SwitchReport

pytestmark = pytest.mark.db

S = TicketStatus
GLPI, CORE = TicketDesk.GLPI, TicketDesk.CORE


class Died(BaseException):
    """The process is gone: nothing may catch it and record anything."""


class Switching:
    def __init__(self, engine: Engine, owner: Engine, session: Session, world: SyncWorld) -> None:
        self.session = session
        self.world = world
        self.factory = make_session_factory(engine)
        self.owner_factory = make_session_factory(owner)
        self.sink = FakeSink(world.clock)
        self.policy = PolicyEngine(world.clock)

    def to(self, target: TicketDesk, **options: bool) -> SwitchReport:
        self.world.clock.advance(MINUTE)
        self.session.commit()
        switch = DeskSwitch(
            self.factory,
            self.owner_factory,
            self.world.clock,
            self.sink,
            self.policy,
            lambda: None,
        )
        return switch.run(target, **options)

    def desk(self) -> str:
        self.session.rollback()
        return self.session.execute(text("SELECT ticket_desk FROM integration_state")).scalar_one()

    def switches(self) -> list[tuple[str, str]]:
        self.session.rollback()
        rows = self.session.scalars(
            select(AuditLog.details)
            .where(AuditLog.action == "integration.switch_desk")
            .order_by(AuditLog.id)
        )
        return [(row["from"], row["to"]) for row in rows]

    def status(self, ticket: Ticket) -> str:
        self.session.rollback()
        self.session.refresh(ticket)
        return ticket.status

    def copy(self, ticket: Ticket):
        (found,) = self.sink.by_reference(ticket.number)
        return found

    def tickets(self) -> dict[str, Ticket]:
        made = {name: file_ticket(self.session, self.world, subject=name) for name in _NAMES}
        move(self.session, self.world, made["working"], S.TRIAGED, S.IN_PROGRESS)
        move(self.session, self.world, made["solved"], S.TRIAGED, S.IN_PROGRESS, S.RESOLVED)
        move(self.session, self.world, made["cancelled"], S.CANCELLED)
        return made


_NAMES = ("new", "working", "solved", "cancelled")
MINUTE = timedelta(minutes=1)


@pytest.fixture
def world(owner_session: Session) -> SyncWorld:
    return build_sync_world(owner_session)


@pytest.fixture
def switching(
    app_engine: Engine, owner_engine: Engine, owner_session: Session, world: SyncWorld
) -> Switching:
    return Switching(app_engine, owner_engine, owner_session, world)


def test_open_tickets_are_copied_and_ended_ones_left_alone_for_good(switching: Switching) -> None:
    tickets = switching.tickets()

    report = switching.to(GLPI)

    assert (report.changed, report.compared, report.skipped) == (True, 3, 1)
    assert switching.desk() == "glpi"
    assert switching.switches() == [("core", "glpi")]
    assert len(switching.sink.tickets) == 3
    assert sync_of(switching.session, tickets["cancelled"]).state == "skipped"
    # The worker does not copy it afterwards either.
    switching.world.clock.advance(MINUTE)
    sync_tickets(
        switching.factory,
        switching.world.clock,
        switching.sink,
        switching.policy,
        lambda: None,
    )
    assert len(switching.sink.tickets) == 3


@pytest.mark.parametrize("later", [False, True])
def test_ended_tickets_are_copied_on_request(switching: Switching, later: bool) -> None:
    tickets = switching.tickets()
    if later:
        switching.to(GLPI)

    switching.to(GLPI, include_closed=True)

    assert switching.desk() == "glpi"
    assert switching.copy(tickets["cancelled"]).fields["status"] == "closed"
    assert len(switching.sink.tickets) == 4


def test_nothing_is_recorded_when_a_change_does_not_stick(switching: Switching) -> None:
    tickets = switching.tickets()
    switching.to(GLPI)
    switching.to(CORE)
    move(switching.session, switching.world, tickets["working"], S.PENDING_USER)
    switching.sink.ignored_fields = {"status"}

    report = switching.to(GLPI)

    assert not report.changed
    assert [d.ticket_number for d in report.differences] == [tickets["working"].number]
    assert (switching.desk(), len(switching.switches())) == ("core", 2)


@pytest.mark.parametrize(("field", "value"), [("priority", "P1"), ("status", "solved")])
def test_every_ticket_is_compared_again_before_the_switch_is_recorded(
    switching: Switching, field: str, value: str
) -> None:
    tickets = switching.tickets()
    changed: list[str] = []

    def technician_between_copy_and_comparison(operation: str, key: str, phase: str) -> None:
        if operation == "read" and phase == "before" and not changed:
            with switching.factory() as session:
                copied = session.scalar(
                    text("SELECT count(*) FROM ticket_sync WHERE state = 'synced'")
                )
            if copied == 3:
                changed.append(key)
                switching.sink.tickets[key].fields[field] = value

    switching.sink.hook = technician_between_copy_and_comparison

    report = switching.to(GLPI)

    assert not report.changed
    assert [d.ticket_number for d in report.differences] == [tickets["new"].number]
    assert switching.desk() == "core"


def test_going_back_takes_what_was_done_over_there(switching: Switching) -> None:
    tickets = switching.tickets()
    switching.to(GLPI)
    external = switching.sink.id_of(tickets["working"].number)
    switching.sink.tech_set(external, status="solved", priority="P1")
    switching.sink.tech_comment(external, "Đã xử lý xong.")

    report = switching.to(CORE)

    assert report.changed, report
    assert switching.desk() == "core"
    assert switching.status(tickets["working"]) == "resolved"
    assert tickets["working"].priority == "P1"
    assert switching.switches() == [("core", "glpi"), ("glpi", "core")]


def test_back_and_forth_copies_no_ticket_twice_and_this_side_stands(
    switching: Switching,
) -> None:
    tickets = switching.tickets()
    switching.to(GLPI)
    switching.to(CORE)
    # Work done here, and a stray change over there while it was not in use.
    move(switching.session, switching.world, tickets["new"], S.TRIAGED, S.IN_PROGRESS)
    move(switching.session, switching.world, tickets["working"], S.PENDING_USER)
    stray = switching.sink.id_of(tickets["working"].number)
    switching.sink.tech_set(stray, status="solved", priority="P1")

    report = switching.to(GLPI)

    assert report.changed, report
    assert len(switching.sink.tickets) == 3
    assert switching.copy(tickets["new"]).fields["status"] == "working"
    assert switching.copy(tickets["working"]).fields["status"] == "waiting"
    assert switching.copy(tickets["working"]).fields["priority"] == tickets["working"].priority
    assert switching.status(tickets["working"]) == "pending_user"


def test_a_conflict_blocks_until_it_is_accepted(switching: Switching) -> None:
    tickets = switching.tickets()
    switching.to(GLPI)
    switching.sink.tech_delete(switching.sink.id_of(tickets["new"].number))

    blocked = switching.to(CORE)
    accepted = switching.to(CORE, accept_conflicts=True)

    assert not blocked.changed
    assert [d.ticket_number for d in blocked.differences] == [tickets["new"].number]
    assert accepted.changed
    assert [d.ticket_number for d in accepted.accepted] == [tickets["new"].number]
    assert switching.desk() == "core"


def test_an_ended_ticket_reopened_over_there_blocks_too(switching: Switching) -> None:
    ticket = switching.tickets()["working"]
    switching.to(GLPI)
    there = switching.sink.id_of(ticket.number)
    switching.sink.tech_set(there, status="closed")
    sync_tickets(
        switching.factory, switching.world.clock, switching.sink, switching.policy, lambda: None
    )
    assert switching.status(ticket) == "closed"
    switching.world.clock.advance(MINUTE)
    switching.sink.tech_set(there, status="working")

    blocked = switching.to(CORE)

    assert not blocked.changed
    assert [d.ticket_number for d in blocked.differences] == [ticket.number]
    assert switching.to(CORE, accept_conflicts=True).changed


@pytest.mark.parametrize("direction", ["to_glpi", "to_core"])
def test_dying_at_every_external_call_of_a_switch_and_running_it_again(
    switching: Switching, direction: str
) -> None:
    tickets = switching.tickets()
    target = GLPI
    if direction == "to_core":
        switching.to(GLPI)
        switching.sink.tech_set(switching.sink.id_of(tickets["new"].number), status="working")
        switching.sink.tech_comment(switching.sink.id_of(tickets["new"].number), "đang xem")
        target = CORE
    before = switching.desk()
    died: set[tuple[str, str, str]] = set()
    assert before != target.value

    def die_once_at_each_point(operation: str, key: str, phase: str) -> None:
        if (operation, key, phase) not in died:
            died.add((operation, key, phase))
            raise Died

    switching.sink.hook = die_once_at_each_point
    report = None
    for _ in range(500):
        try:
            report = switching.to(target)
            if report.changed:
                break
        except Died:
            # The next attempt may come after the retry delay of a create that was cut off.
            switching.world.clock.advance(MINUTE)
    else:
        pytest.fail(f"never finished: {report}")

    assert len(died) > 10
    assert switching.desk() == target.value
    assert len(switching.sink.tickets) == 3
    for name in ("new", "working", "solved"):
        copy = switching.copy(tickets[name])
        assert len({note.event_id for note in copy.notes.values()}) == len(copy.notes)
    if direction == "to_core":
        assert switching.status(tickets["new"]) == "in_progress"


def test_nothing_is_recorded_while_the_other_side_cannot_be_reached(switching: Switching) -> None:
    switching.tickets()

    def down(operation: str, key: str, phase: str) -> None:
        if operation == "create":
            raise UnreachableSinkError("không tới được")

    switching.sink.hook = down

    with pytest.raises(UnreachableSinkError):
        switching.to(GLPI)

    assert switching.desk() == "core"


@pytest.fixture
def command(
    settings: Settings,
    test_database: str,
    switching: Switching,
    app_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[..., object]:
    values = {
        "DB_NAME": test_database,
        "GLPI_BASE_URL": "http://glpi.test",
        "GLPI_CLIENT_ID": "c",
        "GLPI_CLIENT_SECRET": "s",
        "GLPI_USERNAME": "u",
        "GLPI_PASSWORD": "p",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(cli, "GlpiTicketSink", lambda _settings: switching.sink)
    switching.session.commit()
    app_engine.dispose()

    def run(*arguments: str) -> object:
        return CliRunner().invoke(cli.app, ["switch-desk", *arguments])

    return run


def test_the_command_switches_and_says_what_to_set(switching: Switching, command) -> None:
    result = command("--to", "glpi", "--yes")

    assert result.exit_code == 0, result.output
    assert "TICKET_DESK=glpi" in result.output
    assert switching.desk() == "glpi"


def test_the_command_asks_before_trusting_that_the_api_is_stopped(
    switching: Switching, command
) -> None:
    result = command("--to", "glpi")

    assert result.exit_code == 1
    assert "API" in result.output
    assert switching.desk() == "core"


@pytest.mark.parametrize("running", ["worker", "api"])
def test_the_command_refuses_while_a_process_is_running(
    settings: Settings, test_database: str, switching: Switching, command, running: str
) -> None:
    engine = make_engine(settings, database=test_database)
    lock = WorkerLock(engine)
    connection = None
    try:
        if running == "worker":
            assert lock.try_acquire()
        else:
            connection = engine.connect()
            connection.execute(text("SELECT 1"))

        result = command("--to", "glpi", "--yes")

        assert result.exit_code == 1, result.output
        expected = "worker khác" if running == "worker" else "Dừng API"
        assert expected in result.output
        assert switching.desk() == "core"
        assert switching.sink.tickets == {}
    finally:
        lock.release()
        if connection is not None:
            connection.close()
        engine.dispose()
