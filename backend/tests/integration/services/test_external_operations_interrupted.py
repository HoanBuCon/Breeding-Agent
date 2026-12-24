"""The process dies around every call to the external system and every commit, two processes meet
on one operation, and the external system is slow. Nothing may be done twice or be lost
(FR-EXE-03..05, ADR-021)."""

import logging
from collections.abc import Callable
from threading import Barrier, Thread

import pytest
from external_people_rows import NEWCOMER_USERNAME, ExternalPeople
from external_rows import GRANT_GROUP, External
from fake_directory import Stored
from sqlalchemy import event, select, text

from helpdesk.agent.llm.provider import ToolCall
from helpdesk.core.db import lock_employee_quota
from helpdesk.core.directory import TemporaryDirectoryError
from helpdesk.models.integration import ExternalOperation
from helpdesk.models.itsm import ApprovalRequest
from helpdesk.models.org import Account

APPROVAL_GROUP = "GRP-RES-KD-BAOGIA"
# More than the calls and commits of any one operation; checked below
POINTS = 24


class Died(BaseException):
    """The process is gone: nothing may catch it and record anything."""


def on_every_step(external: External, step: Callable[[str], None]) -> Callable[[], None]:
    """Call ``step`` before and after every call over there and every commit here. Returns what
    stops the watching."""
    factory = external.rc.session_factory
    before = lambda _session: step("before commit")  # noqa: E731
    after = lambda _session: step("after commit")  # noqa: E731
    event.listen(factory, "before_commit", before)
    event.listen(factory, "after_commit", after)
    external.directory.hook = lambda operation, _username, phase: step(f"{phase} {operation}")

    def stop() -> None:
        event.remove(factory, "before_commit", before)
        event.remove(factory, "after_commit", after)
        external.directory.hook = lambda *_: None

    return stop


def die_at(external: External, point: int | str, act: Callable[[], object]) -> None:
    """``point`` is the number of the step, or its name."""
    seen: list[str] = []

    def step(name: str) -> None:
        seen.append(name)
        if point in (len(seen), name):
            raise Died

    stop = on_every_step(external, step)
    try:
        act()
    except Died:
        pass
    finally:
        stop()


class Scenario:
    fixture = "external"
    command = "add_to_group"
    external: External

    def watched(self) -> Stored | None:
        """The account over there whose password must not be lost."""
        return self.external.remote


class Unlock(Scenario):
    command = "clear_failed_logins"

    def __init__(self, external: External) -> None:
        self.external = external
        external.lock_alice()

    def run(self) -> None:
        self.external.unlock()

    def check_done(self) -> None:
        external = self.external
        assert external.remote.locked_out is False
        assert external.account().status == "active"
        assert len(external.tickets()) == 1
        assert len(external.audits("account.unlock")) == 1
        assert external.stored_result("unlock_account")["status"] == "ok"


class Reset(Scenario):
    command = "end_sessions"

    def __init__(self, external: External) -> None:
        self.external = external

    def run(self) -> None:
        self.external.reset()

    def check_done(self) -> None:
        external = self.external
        assert external.delivered_passwords() == [external.remote.password]
        assert external.account().must_change_password is True
        assert len(external.tickets()) == 1
        assert len(external.audits("account.reset_password")) == 1
        assert external.stored_result("reset_password")["status"] == "ok"


class Grant(Scenario):
    def __init__(self, external: External) -> None:
        self.external = external

    def run(self) -> None:
        self.external.grant()

    def check_done(self) -> None:
        external = self.external
        assert GRANT_GROUP in external.remote.groups
        assert external.groups() == {GRANT_GROUP: "self_service"}
        assert len(external.tickets()) == 1
        assert len(external.audits("access.request")) == 1
        assert external.stored_result("request_access")["status"] == "ok"


class Approval(Scenario):
    def __init__(self, external: External) -> None:
        self.external = external
        self.number = external.file_approval().number

    @property
    def status(self) -> str:
        rows = self.external.rows(ApprovalRequest)
        return next(row.status for row in rows if row.number == self.number)

    def run(self) -> None:
        if self.status == "pending":
            self.external.decide(self.number)

    def check_done(self) -> None:
        external = self.external
        assert self.status == "executed"
        assert APPROVAL_GROUP in external.remote.groups
        assert external.groups() == {APPROVAL_GROUP: "approval"}
        assert [ticket.status for ticket in external.tickets()] == ["resolved"]
        assert len(external.audits("approval.execute")) == 1
        assert len(external.events()) == 1


class Revoke(Scenario):
    command = "remove_from_group"

    def __init__(self, external: External) -> None:
        self.external = external
        external.hold()

    def run(self) -> None:
        if self.external.groups():
            self.external.revoke()

    def check_done(self) -> None:
        external = self.external
        assert GRANT_GROUP not in external.remote.groups
        assert external.groups() == {}
        assert len(external.tickets()) == 1
        assert len(external.audits("access.revoke")) == 1


class PeopleScenario(Scenario):
    fixture = "company"
    external: ExternalPeople  # pyright: ignore[reportIncompatibleVariableOverride]


class Onboard(PeopleScenario):
    command = "enable_account"

    def __init__(self, external: ExternalPeople) -> None:
        self.external = external

    def watched(self) -> Stored | None:
        return self.external.directory.accounts.get(NEWCOMER_USERNAME)

    def run(self) -> None:
        if self.external.employee(self.external.newcomer).employment_status == "pre_hire":
            self.external.onboard()

    def check_done(self) -> None:
        external = self.external
        assert external.new_remote.enabled is True
        assert external.delivered_passwords() == [external.new_remote.password]
        assert external.held(external.newcomer) == ["GRP-KD-ALL", "GRP-RES-CHUNG"]
        assert external.cases() == ["joiner"]
        assert len(external.tickets()) == 1
        assert len(external.audits("jml.onboard")) == 1


class Transfer(PeopleScenario):
    command = "join_groups"

    def __init__(self, external: ExternalPeople) -> None:
        self.external = external

    def run(self) -> None:
        if self.external.department_of(self.external.alice) == "KT":
            self.external.transfer()

    def check_done(self) -> None:
        external = self.external
        assert external.department_of(external.alice) == "KD"
        assert set(external.held()) == external.remote.groups
        assert external.cases() == ["mover"]
        assert len(external.tickets()) == 1
        assert len(external.audits("jml.transfer")) == 1


class Offboard(PeopleScenario):
    command = "leave_all_groups"

    def __init__(self, external: ExternalPeople) -> None:
        self.external = external

    def run(self) -> None:
        if self.external.employee(self.external.alice).employment_status == "active":
            self.external.offboard()

    def check_done(self) -> None:
        external = self.external
        assert (external.remote.enabled, external.remote.sessions) == (False, 0)
        assert external.remote.groups == set()
        assert external.held() == []
        assert external.account().status == "disabled"
        assert external.cases() == ["leaver"]
        assert len(external.tickets()) == 1
        assert len(external.audits("jml.offboard")) == 1


class ReleaseHold(PeopleScenario):
    command = "enable_account"

    def __init__(self, external: ExternalPeople) -> None:
        self.external = external
        external.lock_here("security_hold")
        external.remote.enabled = False

    def run(self) -> None:
        if self.external.account().status == "locked":
            self.external.admin_unlock()

    def check_done(self) -> None:
        external = self.external
        assert external.remote.enabled is True
        assert external.remote.must_change_password is True
        assert external.account().lock_reason is None
        assert len(external.audits("account.release_security_hold")) == 1


class ReleaseWithReset(ReleaseHold):
    def run(self) -> None:
        if self.external.account().status == "locked":
            self.external.admin_unlock(reset=True)

    def check_done(self) -> None:
        super().check_done()
        assert self.external.delivered_passwords() == [self.external.remote.password]


# One for each way of being made good: a new secret, an approval, a new person. These die at every
# step; the others share their code and die once, after the command and before the record.
REPRESENTATIVES = [Reset, Approval, Onboard]
OTHERS = [Unlock, Grant, Revoke, Transfer, Offboard, ReleaseHold, ReleaseWithReset]


@pytest.fixture
def scenario(request: pytest.FixtureRequest, scenario_type: type[Scenario]):
    return scenario_type(request.getfixturevalue(scenario_type.fixture))  # pyright: ignore[reportCallIssue]


def check_nothing_is_lost(scenario: Scenario) -> None:
    """What must hold at any moment, however the process ended."""
    external = scenario.external  # type: ignore[attr-defined]
    pending = [row for row in external.rows(ExternalOperation) if row.state == "pending"]
    remote = scenario.watched()
    if remote and remote.password not in ("original-password", ""):
        # Either the user has the password, or somebody is still going to set a new one.
        assert pending or external.delivered_passwords() == [remote.password]
    if isinstance(scenario, Approval) and scenario.status == "executed":
        assert remote is not None
        assert APPROVAL_GROUP in remote.groups


def recover(scenario) -> None:
    """The worker takes up what was recorded; what was not is asked for again, the way a resumed
    graph or a second click would."""
    external = scenario.external
    external.work()
    scenario.run()
    external.work()


@pytest.mark.parametrize("point", range(1, POINTS + 1))
@pytest.mark.parametrize("scenario_type", REPRESENTATIVES)
def test_dying_at_any_point_is_made_good(scenario, point: int) -> None:
    external = scenario.external

    die_at(external, point, scenario.run)

    check_nothing_is_lost(scenario)
    recover(scenario)
    scenario.check_done()
    assert len(external.rows(ExternalOperation)) == 1


@pytest.mark.parametrize("point", range(1, POINTS + 1))
@pytest.mark.parametrize("scenario_type", REPRESENTATIVES)
def test_the_worker_dying_at_any_point_is_made_good(scenario, point: int) -> None:
    external = scenario.external
    external.directory.failures[scenario.command] = TemporaryDirectoryError("máy chủ bận")
    scenario.run()
    external.directory.failures.clear()

    die_at(external, point, external.work)

    check_nothing_is_lost(scenario)
    external.work()
    scenario.check_done()


@pytest.mark.parametrize("scenario_type", REPRESENTATIVES)
def test_every_point_is_covered(scenario) -> None:
    seen: list[str] = []
    stop = on_every_step(scenario.external, seen.append)

    scenario.run()

    stop()
    assert 0 < len(seen) <= POINTS


@pytest.mark.parametrize("scenario_type", OTHERS)
def test_dying_between_the_command_and_the_record_is_made_good(scenario) -> None:
    external = scenario.external

    die_at(external, f"after {scenario.command}", scenario.run)

    assert external.directory.calls.count(scenario.command) == 1
    check_nothing_is_lost(scenario)
    recover(scenario)
    scenario.check_done()
    assert len(external.rows(ExternalOperation)) == 1


@pytest.mark.parametrize("scenario_type", REPRESENTATIVES)
def test_no_lock_is_held_while_the_external_system_answers(scenario) -> None:
    """Another transaction takes every lock the operation uses, from inside each call."""
    external = scenario.external
    blocked: list[str] = []

    def take_the_locks(operation: str, _username: str, _phase: str) -> None:
        with external.rc.session_factory() as session:
            try:
                session.execute(text("SET LOCAL lock_timeout = '500ms'"))
                lock_employee_quota(session, external.alice.id)
                for model in (Account, ApprovalRequest, ExternalOperation):
                    session.execute(select(model.id).with_for_update(nowait=True)).all()
            except Exception as error:
                blocked.append(f"{operation}: {type(error).__name__}")

    external.directory.hook = take_the_locks

    scenario.run()

    assert blocked == []
    scenario.check_done()


@pytest.mark.parametrize("scenario_type", REPRESENTATIVES)
def test_the_worker_leaves_an_operation_somebody_is_working_on(scenario) -> None:
    external = scenario.external
    passes: list[int] = []

    def another_worker(_operation: str, _username: str, phase: str) -> None:
        if phase == "after" and external.rows(ExternalOperation) and not passes:
            passes.append(1)
            external.operations.resume_due(lambda: None)

    external.directory.hook = another_worker

    scenario.run()

    assert passes
    scenario.check_done()
    assert external.operation.attempts == 1


@pytest.mark.parametrize("scenario_type", REPRESENTATIVES)
def test_one_who_was_overtaken_writes_nothing(scenario) -> None:
    """The first attempt stalls past its lease after reading back; a worker finishes."""
    external = scenario.external
    taken: list[int] = []

    def stall(operation: str, _username: str, phase: str) -> None:
        rows = external.rows(ExternalOperation)
        read_back = operation == "read_account" and phase == "after" and rows
        if read_back and rows[0].command_sent and not taken:
            taken.append(1)
            external.work()

    external.directory.hook = stall

    scenario.run()

    assert taken
    scenario.check_done()


def test_two_conversations_at_once_make_one_operation(external: External) -> None:
    external.lock_alice()
    external.open_conversation("c-2")
    both_have_read = Barrier(2, timeout=10)

    def meet(operation: str, _username: str, phase: str) -> None:
        first_reads = external.directory.calls.count("read_account") <= 2
        if operation == "read_account" and phase == "after" and first_reads:
            both_have_read.wait()

    external.directory.hook = meet
    results = []
    threads = [
        Thread(
            target=lambda name=name: results.append(
                external.gateway.execute_batch(
                    external.conversations[name][0],
                    external.conversations[name][1],
                    [ToolCall(id="call-1", name="unlock_account", arguments="{}")],
                    writes_left=5,
                    request_id=name,
                )
            )
        )
        for name in ("c-1", "c-2")
    ]

    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert len(results) == 2
    assert len(external.rows(ExternalOperation)) == 1
    assert external.directory.writes == ["clear_failed_logins"]
    assert len(external.audits("account.unlock")) == 1


@pytest.mark.parametrize("fails_first", [False, True])
def test_the_temporary_password_is_only_in_the_device_message(
    external: External, caplog: pytest.LogCaptureFixture, fails_first: bool
) -> None:
    caplog.set_level(logging.DEBUG)
    tried: list[str] = []
    external.directory.hook = lambda operation, _u, phase: (
        tried.append(external.remote.password)
        if operation == "set_temporary_password" and phase == "after"
        else None
    )
    if fails_first:
        external.directory.failures["end_sessions"] = TemporaryDirectoryError("máy chủ bận")

    external.reset()
    external.directory.failures.clear()
    external.work()

    delivered = external.remote.password
    assert external.delivered_passwords() == [delivered]
    assert external.all_rows_containing(delivered) == {"device_messages"}
    for password in set(tried) - {delivered}:
        assert external.all_rows_containing(password) == set()
    assert all(password not in caplog.text for password in tried)
    assert len(tried) == (2 if fails_first else 1)
