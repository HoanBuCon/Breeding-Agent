"""Giving up one's own access when an external system holds the groups (SV-05), and what the agent
reads about an account there (FR-IDP-01), with a fake directory."""

from types import SimpleNamespace

import pytest
from access_rows import portal_ctx
from external_rows import GRANT_GROUP, External
from sqlalchemy import update

from helpdesk.core.directory import (
    DirectoryError,
    DirectoryRejectedError,
    TemporaryDirectoryError,
    UnreachableDirectoryError,
)
from helpdesk.core.errors import DomainError
from helpdesk.models.access import Group
from helpdesk.models.integration import ExternalOperation
from helpdesk.models.org import Employee
from helpdesk.policy.decision import Decision
from helpdesk.services.requests import access

DOWN = TemporaryDirectoryError("máy chủ bận")


def waiting_removal(external: External) -> None:
    external.hold()
    external.directory.failures["remove_from_group"] = DOWN
    assert external.revoke().status == "pending"
    external.directory.failures.clear()


def listed(external: External) -> dict[str, bool]:
    """Resource code to ``removal_pending``, as the access page shows it."""
    with external.rc.session_factory() as session:
        rows = access.list_my_memberships(session, portal_ctx(external.alice))
    return {row["resource_code"]: row["removal_pending"] for row in rows}


def test_access_is_removed_over_there_and_then_written_down(external: External) -> None:
    external.hold()

    answer = external.revoke("kt-chungtu")

    (ticket,) = external.tickets()
    assert (answer.status, answer.resource_code, answer.ticket_number) == (
        "revoked",
        "KT-CHUNGTU",
        ticket.number,
    )
    assert external.directory.writes == ["remove_from_group"]
    assert GRANT_GROUP not in external.remote.groups
    assert external.groups() == {}
    assert ticket.status == "resolved"
    assert len(external.audits("access.revoke")) == 1


def test_a_default_group_is_not_given_up_over_there(external: External) -> None:
    external.hold("CHUNG")
    external.owner.execute(
        update(Group).where(Group.code == "GRP-RES-CHUNG").values(kind="department_default")
    )
    external.owner.commit()

    with pytest.raises(DomainError) as error:
        external.revoke("CHUNG")

    assert error.value.code == "default_access_not_removable"
    assert external.directory.writes == []
    assert external.rows(ExternalOperation) == []


def test_what_is_not_held_over_there_is_not_removed(external: External) -> None:
    external.hold()
    external.remote.groups.clear()

    with pytest.raises(DomainError) as error:
        external.revoke()

    assert error.value.code == "access_not_held"
    assert external.directory.writes == []


def test_nothing_is_removed_when_the_account_cannot_be_read(external: External) -> None:
    external.hold()
    external.directory.failures["read_account"] = UnreachableDirectoryError("không tới được")

    with pytest.raises(UnreachableDirectoryError):
        external.revoke()

    assert external.directory.writes == []
    assert external.groups() == {GRANT_GROUP: "self_service"}
    assert external.tickets() == []


def test_a_removal_not_confirmed_is_not_reported_as_done(external: External) -> None:
    waiting_removal(external)

    again = external.revoke()

    assert (again.status, again.ticket_number) == ("pending", None)
    assert external.operation.attempts == 1
    assert external.directory.writes == ["remove_from_group"]
    assert listed(external) == {"KT-CHUNGTU": True}
    assert external.tickets() == []
    assert external.audits("access.revoke") == []

    external.work()

    assert external.operation.state == "done"
    assert listed(external) == {}
    assert len(external.tickets()) == 1


def test_a_command_without_effect_is_not_success(external: External) -> None:
    external.hold()

    def stays(operation: str, _username: str, phase: str) -> None:
        if operation == "remove_from_group" and phase == "after":
            external.remote.groups.add(GRANT_GROUP)

    external.directory.hook = stays

    assert external.revoke().status == "pending"
    assert external.tickets() == []


def test_a_removal_the_system_refuses_goes_to_it(external: External) -> None:
    external.hold()
    external.directory.failures["remove_from_group"] = DirectoryRejectedError("không được phép")

    answer = external.revoke()

    (ticket,) = external.tickets()
    assert (answer.status, answer.ticket_number) == ("failed", ticket.number)
    assert ticket.assigned_group == "IT_ADMIN"
    assert external.groups() == {GRANT_GROUP: "self_service"}
    assert external.audits("access.revoke") == []


def test_the_worker_does_not_remove_for_someone_who_has_left(external: External) -> None:
    waiting_removal(external)
    external.owner.get_one(Employee, external.alice.id).employment_status = "terminated"
    external.owner.commit()

    external.work()

    assert external.operation.state == "failed"
    assert external.directory.writes == ["remove_from_group"]
    assert GRANT_GROUP in external.remote.groups
    assert len(external.audits("access.revoke", outcome="denied")) == 1


def test_another_reading_keeps_the_membership_until_the_removal_is_written(
    external: External,
) -> None:
    """The group is gone over there, the record of it is not yet made."""
    waiting_removal(external)
    external.remote.groups.discard(GRANT_GROUP)
    external.lock_alice()

    external.unlock()

    assert external.groups() == {GRANT_GROUP: "self_service"}


def test_a_resource_being_removed_is_not_called_already_granted(external: External) -> None:
    waiting_removal(external)

    result = external.grant()

    assert result.status == "error"
    assert result.content["data"]["code"] == "access_removal_pending"


def account_status(external: External):
    return external.call("get_my_account_status")


def test_the_status_is_read_over_there(external: External) -> None:
    external.lock_alice()

    assert account_status(external).content["data"] == {
        "account_status": "locked",
        "lock_reason": "failed_logins",
    }

    external.remote.locked_out = False
    external.remote.enabled = False

    assert (
        external.call("get_my_account_status", call_id="2").content["data"]["account_status"]
        == "disabled"
    )


@pytest.mark.parametrize(
    "error", [UnreachableDirectoryError("không tới được"), DirectoryRejectedError("không thấy")]
)
@pytest.mark.parametrize("tool", ["get_my_account_status", "list_my_access"])
def test_the_copy_is_not_shown_when_the_account_cannot_be_read(
    external: External, tool: str, error: DirectoryError
) -> None:
    external.hold()
    external.directory.failures["read_account"] = error

    result = external.call(tool)

    assert result.status == "error"
    assert set(result.content["data"]) == {"code", "message"}
    assert "Không đọc được" in result.content["data"]["message"]


def test_a_refused_account_is_not_called_unreachable(external: External) -> None:
    external.directory.failures["read_account"] = DirectoryRejectedError("không thấy")

    message = external.unlock().content["data"]["message"]

    assert "bộ phận IT" in message
    assert "Không liên lạc được" not in message


def test_the_access_list_is_read_over_there(external: External) -> None:
    external.hold()
    external.remote.groups.clear()

    assert external.call("list_my_access").content["data"]["access"] == []


def test_a_finished_removal_no_longer_counts_as_waiting(external: External) -> None:
    external.hold()
    assert external.revoke().status == "revoked"

    external.hold()

    assert listed(external) == {"KT-CHUNGTU": False}


def test_a_refusal_is_not_answered_as_a_removal(external: External) -> None:
    """No rule refuses a removal of one's own today; one added later must be obeyed."""
    external.hold()
    external.policy = SimpleNamespace(  # pyright: ignore[reportAttributeAccessIssue]
        check=lambda *_: Decision(outcome="denied", reason="not_now", user_hint="Chưa được.")
    )

    answer = external.revoke()

    assert answer.status_code == 403
    assert external.directory.writes == []
    assert external.rows(ExternalOperation) == []
