"""Changes of an external account system in two steps (FR-EXE-01..07), with a fake directory."""

from datetime import timedelta
from typing import Any

import pytest
from access_rows import portal_ctx
from external_rows import GRANT_GROUP, External
from sqlalchemy import event

from helpdesk.api.errors import status_of
from helpdesk.contract.tools import ToolCall
from helpdesk.core.config import IdentityProvider
from helpdesk.core.directory import (
    DirectoryError,
    DirectoryRejectedError,
    TemporaryDirectoryError,
    UnreachableDirectoryError,
)
from helpdesk.core.errors import DomainError
from helpdesk.gateway.gateway import recorded_result
from helpdesk.models.enums import ExternalOperationKind
from helpdesk.models.integration import ExternalOperation
from helpdesk.models.itsm import ApprovalRequest
from helpdesk.models.org import Employee
from helpdesk.policy.decision import Decision
from helpdesk.preflight import (
    NotReadyError,
    check_integration_state,
    require_directory,
    require_portal,
)
from helpdesk.services.identity import authentication
from helpdesk.services.integration.identity_operations import (
    FIRST_RETRY_DELAY,
    MAX_ATTEMPTS,
)
from helpdesk.services.people import employee_lifecycle
from helpdesk.services.result import PendingChange
from helpdesk.worker import (
    EXPIRY_JOB_NAME,
    IDENTITY_JOB_NAME,
    RECONCILE_JOB_NAME,
    configured_jobs,
)

DOWN = TemporaryDirectoryError("máy chủ bận")
# For calls that must be refused before they look at anything
NOTHING: Any = None
UNUSED: Any = {"policy": None, "clock": None}
UNUSED_RNG: Any = {**UNUSED, "rng": None}


def code_of(result) -> str:
    return result.content["data"]["code"]


def fail(external: External, operation: str, error: DirectoryError = DOWN) -> None:
    external.directory.failures[operation] = error


def recover(external: External) -> None:
    external.directory.failures.clear()


def approval_of(external: External, number: str) -> ApprovalRequest:
    return next(row for row in external.rows(ApprovalRequest) if row.number == number)


# FR-EXE-01: the state is read over there first


def test_unlock_is_done_over_there_and_then_written_down(external: External) -> None:
    external.lock_alice()

    result = external.unlock()

    assert result.status == "ok"
    assert result.content["data"]["account_status"] == "active"
    assert external.remote.locked_out is False
    assert external.account().status == "active"
    assert external.operation.state == "done"
    assert external.invocation("unlock_account").state == "done"
    assert len(external.tickets()) == 1
    assert len(external.audits("account.unlock")) == 1
    assert external.events() == []  # the answer itself says it is done


def test_reset_sets_the_password_over_there_and_sends_it_to_the_device(
    external: External,
) -> None:
    external.lock_alice()

    result = external.reset()

    assert result.status == "ok"
    assert external.directory.writes == [
        "set_temporary_password",
        "clear_failed_logins",
        "end_sessions",
    ]
    assert external.delivered_passwords() == [external.remote.password]
    assert external.remote.sessions == 0
    account = external.account()
    assert (account.status, account.must_change_password) == ("active", True)
    assert account.password_hash == "x"  # the password is kept over there only


def test_approved_access_is_executed_once_the_group_is_read_back(external: External) -> None:
    approval = external.file_approval()

    answer = external.decide(approval.number)

    assert (answer.approval_status, answer.ticket_status) == ("executed", "resolved")
    assert "GRP-RES-KD-BAOGIA" in external.remote.groups
    assert external.groups()["GRP-RES-KD-BAOGIA"] == "approval"


def test_nothing_happens_when_the_account_cannot_be_read(external: External) -> None:
    external.account()
    fail(external, "read_account", UnreachableDirectoryError("không tới được"))

    result = external.unlock()

    assert result.status == "error"
    assert code_of(result) == "directory_unreachable"
    assert external.directory.writes == []
    assert external.rows(ExternalOperation) == []
    assert external.tickets() == []


def test_an_unreachable_system_leaves_the_approval_waiting(external: External) -> None:
    approval = external.file_approval()
    fail(external, "read_account", UnreachableDirectoryError("không tới được"))

    with pytest.raises(UnreachableDirectoryError):
        external.decide(approval.number)

    assert status_of(UnreachableDirectoryError("x")) == 503
    assert approval_of(external, approval.number).status == "pending"
    recover(external)
    assert external.decide(approval.number).approval_status == "executed"


def test_a_stranger_learns_nothing_and_nothing_is_read(external: External) -> None:
    approval = external.file_approval()
    reads = len(external.directory.calls)

    answer = external.decide(approval.number, approver=external.world.director)

    assert answer.status_code == 404
    assert len(external.directory.calls) == reads


def test_the_state_read_over_there_beats_the_copy(external: External) -> None:
    account = external.account()
    account.status, account.lock_reason = "locked", "failed_logins"
    external.owner.commit()

    result = external.unlock()

    assert code_of(result) == "account_not_locked"  # over there it is not
    assert external.directory.writes == []


def test_a_disabled_account_is_not_enabled_by_an_unlock(external: External) -> None:
    external.lock_alice()
    external.remote.enabled = False

    result = external.unlock()

    assert result.status != "ok"
    assert external.remote.enabled is False
    assert external.directory.writes == []
    assert external.rows(ExternalOperation) == []


def test_the_security_hold_is_kept_and_still_refuses(external: External) -> None:
    account = external.account()
    account.status, account.lock_reason = "locked", "security_hold"
    external.owner.commit()

    result = external.unlock()

    assert result.status == "denied"
    assert result.content["policy"]["rule_ids"] == ["BR-04"]
    assert external.account().lock_reason == "security_hold"
    assert external.directory.writes == []


def test_groups_follow_the_system_and_keep_where_they_came_from(external: External) -> None:
    external.grant()
    external.remote.groups.add("GRP-RES-CHUNG")

    external.grant("KD-HOPDONG", call_id="call-2")

    assert external.groups() == {GRANT_GROUP: "self_service", "GRP-RES-CHUNG": "directory"}
    external.remote.groups.remove(GRANT_GROUP)
    external.grant("KD-HOPDONG", call_id="call-3")
    assert GRANT_GROUP not in external.groups()


# FR-EXE-02: no operation unless the rules allow


def test_a_refused_request_records_no_operation(external: External) -> None:
    result = external.unlock()  # not locked

    assert result.status == "error"
    assert external.rows(ExternalOperation) == []
    assert external.directory.writes == []


def test_waiting_operations_count_against_the_self_service_limit(external: External) -> None:
    for number in range(2):
        external.open_conversation(f"ok-{number}")
        external.lock_alice()
        assert external.unlock(conversation=f"ok-{number}").status == "ok"
    fail(external, "set_temporary_password")
    assert code_of(external.reset()) == "pending_external"
    external.lock_alice()
    external.open_conversation("c-2")

    result = external.unlock(conversation="c-2")

    assert result.status == "denied"
    assert result.content["policy"]["rule_ids"] == ["BR-06"]


def test_a_waiting_operation_does_not_block_itself(external: External) -> None:
    for number in range(2):
        external.open_conversation(f"ok-{number}")
        external.lock_alice()
        assert external.unlock(conversation=f"ok-{number}").status == "ok"
    external.lock_alice()
    fail(external, "clear_failed_logins")
    assert code_of(external.unlock()) == "pending_external"
    recover(external)

    external.work()

    assert external.rows(ExternalOperation)[-1].state == "done"


# FR-EXE-03: success only once it is read back


def test_a_command_that_changes_nothing_is_not_success(external: External) -> None:
    def undo(operation: str, _username: str, phase: str) -> None:
        if operation == "add_to_group" and phase == "after":
            external.remote.groups.clear()

    external.directory.hook = undo

    result = external.grant()

    assert code_of(result) == "pending_external"
    assert external.operation.state == "pending"
    assert external.tickets() == []
    assert external.audits("access.request") == []


def test_an_approval_that_cannot_be_confirmed_stays_approved(external: External) -> None:
    approval = external.file_approval()
    fail(external, "add_to_group")

    answer = external.decide(approval.number)

    assert (answer.approval_status, answer.ticket_status) == ("approved", "pending_approval")
    assert approval_of(external, approval.number).executed_at is None
    recover(external)
    external.work()
    assert approval_of(external, approval.number).status == "executed"
    assert [event.payload["outcome"] for event in external.events()] == ["executed"]


# FR-EXE-04: one operation


@pytest.fixture
def waiting_unlock(external: External) -> External:
    external.lock_alice()
    fail(external, "clear_failed_logins")
    assert code_of(external.unlock()) == "pending_external"
    return external


def test_the_wait_does_not_read_as_success_and_asking_again_reports_it(
    waiting_unlock: External,
) -> None:
    row = waiting_unlock.invocation("unlock_account")
    assert (row.state, (row.result or {})["status"]) == ("waiting", "error")
    assert "CHƯA hoàn tất" in (row.result or {})["data"]["message"]
    calls = list(waiting_unlock.directory.calls)

    again = waiting_unlock.unlock(call_id="call-2")

    assert code_of(again) == "pending_external"
    assert waiting_unlock.directory.calls == calls
    assert len(waiting_unlock.rows(ExternalOperation)) == 1


def test_another_conversation_joins_the_waiting_operation(waiting_unlock: External) -> None:
    waiting_unlock.open_conversation("c-2")

    other = waiting_unlock.unlock(conversation="c-2")

    assert code_of(other) == "pending_external"
    assert len(waiting_unlock.rows(ExternalOperation)) == 1
    assert waiting_unlock.invocation("unlock_account").natural_key is None
    assert waiting_unlock.directory.writes == ["clear_failed_logins"]


# FR-EXE-05: taken up again, after asking the rules again


def test_the_worker_finishes_and_tells_the_conversation(waiting_unlock: External) -> None:
    recover(waiting_unlock)
    waiting_unlock.conversation_closed()

    waiting_unlock.work()

    row = waiting_unlock.invocation("unlock_account")
    assert (row.state, (row.result or {})["status"]) == ("done", "ok")
    assert waiting_unlock.remote.locked_out is False
    (event,) = waiting_unlock.events()
    assert event.kind == "ticket_status_changed"
    assert event.payload["ticket_number"] == waiting_unlock.tickets()[0].number
    assert "Đã hoàn tất" in event.payload["note"]


def test_the_worker_does_not_finish_after_the_verification_expired(
    waiting_unlock: External,
) -> None:
    recover(waiting_unlock)
    waiting_unlock.clock.advance(timedelta(minutes=20))

    waiting_unlock.operations.resume_due(lambda: None)

    assert waiting_unlock.operation.state == "failed"
    assert waiting_unlock.remote.locked_out is True


def test_the_worker_waits_for_the_retry_time_which_doubles(waiting_unlock: External) -> None:
    writes = list(waiting_unlock.directory.writes)

    waiting_unlock.clock.advance(FIRST_RETRY_DELAY - timedelta(seconds=1))
    waiting_unlock.operations.resume_due(lambda: None)
    assert waiting_unlock.directory.writes == writes

    waiting_unlock.clock.advance(timedelta(seconds=1))
    waiting_unlock.operations.resume_due(lambda: None)
    next_in = waiting_unlock.operation.next_attempt_at - waiting_unlock.clock.now()
    assert next_in == FIRST_RETRY_DELAY * 2


def test_the_worker_does_not_finish_what_is_no_longer_allowed(external: External) -> None:
    external.lock_alice()
    fail(external, "clear_failed_logins")
    external.unlock()
    recover(external)
    external.remote.enabled = False

    external.work()

    assert external.operation.state == "failed"
    assert external.remote.locked_out is True
    assert external.invocation("unlock_account").decision == "denied"
    assert [ticket.assigned_group for ticket in external.tickets()] == ["IT_ADMIN"]
    assert len(external.audits("account.unlock", "denied")) == 1
    assert len(external.events()) == 1


def test_an_approval_is_not_executed_for_someone_who_has_left(external: External) -> None:
    approval = external.file_approval()
    fail(external, "add_to_group")
    external.decide(approval.number)
    recover(external)
    row = external.owner.get_one(type(external.alice), external.alice.id)
    row.employment_status = "terminated"
    external.owner.commit()

    external.work()

    assert approval_of(external, approval.number).status == "execution_failed"
    assert "GRP-RES-KD-BAOGIA" not in external.remote.groups
    assert external.operation.state == "failed"


def test_a_reset_that_may_have_happened_is_finished_with_a_new_password(
    external: External,
) -> None:
    external.lock_alice()
    fail(external, "end_sessions")
    assert code_of(external.reset()) == "pending_external"
    lost = external.remote.password
    assert external.delivered_passwords() == []
    recover(external)
    # Even a hold placed meanwhile does not leave the user without any password.
    account = external.account()
    account.status, account.lock_reason = "locked", "security_hold"
    external.owner.commit()

    external.work()

    assert external.remote.password != lost
    assert external.delivered_passwords() == [external.remote.password]
    assert external.account().lock_reason == "security_hold"


def test_a_change_already_visible_is_only_written_down(external: External) -> None:
    def fail_the_read_back(operation: str, _username: str, phase: str) -> None:
        if operation == "add_to_group" and phase == "after":
            fail(external, "read_account")

    external.directory.hook = fail_the_read_back
    external.grant()
    recover(external)
    external.directory.hook = lambda *_: None
    # The rules would now refuse (already a member), yet the grant must be recorded.
    external.work()

    assert external.operation.state == "done"
    assert external.remote.groups == {GRANT_GROUP}
    assert external.groups()[GRANT_GROUP] == "self_service"
    assert len(external.tickets()) == 1


def test_a_hold_placed_meanwhile_beats_a_change_already_visible(external: External) -> None:
    external.lock_alice()

    def fail_the_read_back(operation: str, _username: str, phase: str) -> None:
        if operation == "clear_failed_logins" and phase == "after":
            fail(external, "read_account")

    external.directory.hook = fail_the_read_back
    external.unlock()
    recover(external)
    external.directory.hook = lambda *_: None
    account = external.account()
    account.status, account.lock_reason = "locked", "security_hold"
    external.owner.commit()

    external.work()

    assert external.operation.state == "failed"
    assert external.account().lock_reason == "security_hold"
    assert external.audits("account.unlock") == []


def test_a_hold_placed_while_the_unlock_is_on_its_way_stays(external: External) -> None:
    external.lock_alice()

    def hold(operation: str, _username: str, phase: str) -> None:
        if operation == "clear_failed_logins" and phase == "after":
            account = external.account()
            account.status, account.lock_reason = "locked", "security_hold"
            external.owner.commit()

    external.directory.hook = hold

    result = external.unlock()

    assert code_of(result) == "pending_external"
    assert external.account().lock_reason == "security_hold"
    external.work()
    assert external.operation.state == "failed"
    assert external.account().lock_reason == "security_hold"
    assert external.audits("account.unlock") == []


def test_an_older_reading_does_not_undo_a_later_grant(external: External) -> None:
    old = external.operations.observe(external.alice.id)
    external.clock.advance(timedelta(seconds=1))
    external.grant()

    with external.rc.session_factory() as session:
        external.operations.refresher(old)(session)
        session.commit()

    assert external.groups() == {GRANT_GROUP: "self_service"}


def test_a_defect_after_the_decision_does_not_fail_the_answer(external: External) -> None:
    approval = external.file_approval()

    def break_down(operation: str, _username: str, _phase: str) -> None:
        if operation == "add_to_group":
            raise RuntimeError("defect")

    external.directory.hook = break_down

    assert external.decide(approval.number).approval_status == "approved"
    external.directory.hook = lambda *_: None
    external.work()
    assert approval_of(external, approval.number).status == "executed"


def test_a_group_added_by_someone_else_is_not_taken_for_our_own_change(
    external: External,
) -> None:
    """No command of ours went out, so the rules decide, not what is visible over there."""
    approval = external.file_approval()

    def die_once_recorded(_session: object) -> None:
        if external.rows(ExternalOperation):
            raise SystemExit

    factory = external.rc.session_factory
    event.listen(factory, "after_commit", die_once_recorded)
    with pytest.raises(SystemExit):
        external.decide(approval.number)
    event.remove(factory, "after_commit", die_once_recorded)
    external.remote.groups.add("GRP-RES-KD-BAOGIA")
    beneficiary = external.owner.get_one(Employee, external.alice.id)
    beneficiary.employment_status = "terminated"
    external.owner.commit()

    external.work()

    assert approval_of(external, approval.number).status == "execution_failed"


def test_an_interrupted_call_is_closed_with_the_pending_answer(waiting_unlock: External) -> None:
    conversation_id, message_id = waiting_unlock.conversations["c-1"]
    call = ToolCall(id="call-1", name="unlock_account", arguments="{}")

    with waiting_unlock.rc.session_factory() as session:
        stored = recorded_result(session, conversation_id, message_id, call)

    assert stored is not None
    assert code_of(stored) == "pending_external"


def test_the_failure_of_one_who_was_overtaken_changes_nothing(external: External) -> None:
    external.lock_alice()
    taken: list[int] = []

    def stall_then_fail(operation: str, _username: str, phase: str) -> None:
        if operation == "clear_failed_logins" and phase == "before" and not taken:
            taken.append(1)
            external.work()
            raise DOWN

    external.directory.hook = stall_then_fail

    external.unlock()

    operation = external.operation
    assert (operation.state, operation.last_error) == ("done", None)


def test_a_change_is_not_recorded_on_the_state_of_another_account(external: External) -> None:
    observation = external.operations.observe(external.world.bob.id)
    change = PendingChange(
        ExternalOperationKind.UNLOCK_ACCOUNT,
        external.alice.id,
        external.account().id,
        portal_ctx(external.alice),
        Decision(outcome="allow"),
    )

    with external.rc.session_factory() as session, pytest.raises(DomainError) as error:
        external.operations.record(session, change, observation)

    assert error.value.code == "directory_state_stale"


# FR-EXE-06: give up after five attempts


def test_five_failures_hand_over_to_an_it_admin(waiting_unlock: External) -> None:
    for _ in range(MAX_ATTEMPTS - 2):
        waiting_unlock.work()
    assert waiting_unlock.operation.state == "pending"

    waiting_unlock.work()
    waiting_unlock.work()

    operation = waiting_unlock.operation
    assert (operation.state, operation.attempts) == ("failed", MAX_ATTEMPTS)
    assert waiting_unlock.directory.writes == ["clear_failed_logins"] * MAX_ATTEMPTS
    (ticket,) = waiting_unlock.tickets()
    assert (ticket.assigned_group, ticket.status) == ("IT_ADMIN", "new")
    row = waiting_unlock.invocation("unlock_account")
    assert (row.state, row.decision, row.natural_key) == ("done", "error", None)
    assert (row.result or {})["data"]["ticket_number"] == ticket.number
    assert len(waiting_unlock.audits("account.unlock", "error")) == 1
    assert len(waiting_unlock.events()) == 1
    recover(waiting_unlock)
    assert waiting_unlock.unlock(call_id="call-2").status == "ok"  # asking anew is allowed


def test_an_approval_that_keeps_failing_is_closed_as_failed(external: External) -> None:
    approval = external.file_approval()
    fail(external, "add_to_group")
    external.decide(approval.number)

    external.work_until_settled()

    assert approval_of(external, approval.number).status == "execution_failed"
    original, handover = external.tickets()
    assert original.status == "triaged"
    assert (handover.assigned_group, handover.requester_id) == ("IT_ADMIN", external.alice.id)
    assert [event.payload["outcome"] for event in external.events()] == ["execution_failed"]


def test_a_refusal_by_the_system_is_not_retried(external: External) -> None:
    external.lock_alice()
    fail(external, "clear_failed_logins", DirectoryRejectedError("thiếu quyền"))

    result = external.unlock()

    assert code_of(result) == "external_failed"
    assert external.operation.state == "failed"
    assert external.operation.attempts == 1


# FR-EXE-07 and what 3a does not carry over


@pytest.mark.parametrize(
    "operation",
    [
        lambda s: employee_lifecycle.offboard(s, NOTHING, "NV", **UNUSED),
        lambda s: authentication.login(s, NOTHING, username="u", password="p", **UNUSED),
    ],
    ids=["a-change-without-a-reading", "login"],
)
def test_what_is_not_carried_over_refuses_instead_of_changing_the_copy(
    external: External, operation
) -> None:
    with external.rc.session_factory() as session, pytest.raises(DomainError) as error:
        operation(session)

    assert error.value.code == "identity_external"


def test_in_this_mode_only_a_process_with_the_adapter_runs_and_no_portal(
    external: External,
) -> None:
    keycloak = external.rc.settings.model_copy(
        update={"identity_provider": IdentityProvider.KEYCLOAK}
    )

    with external.rc.engine.connect() as connection:
        assert check_integration_state(connection, keycloak) is None
    with pytest.raises(NotReadyError, match="PORTAL_PUBLIC_URL"):
        require_portal(keycloak)
    with pytest.raises(NotReadyError, match="adapter"):
        require_directory(keycloak, False)
    rc = external.rc
    jobs = configured_jobs(rc.settings, rc.session_factory, rc.clock, directory=external.directory)
    assert [job.name for job in jobs] == [IDENTITY_JOB_NAME, EXPIRY_JOB_NAME, RECONCILE_JOB_NAME]
    assert configured_jobs(rc.settings, rc.session_factory, rc.clock) == []
