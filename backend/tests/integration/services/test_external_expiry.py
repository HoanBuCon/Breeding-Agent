"""FR-ACCESS-05 with an external account system: the worker takes away access whose time ran out."""

from datetime import timedelta

import pytest
from external_rows import GRANT_GROUP, External
from sqlalchemy import update

from helpdesk.core.directory import DirectoryRejectedError, TemporaryDirectoryError
from helpdesk.models.access import GroupMembership
from helpdesk.models.integration import ExternalOperation
from helpdesk.models.itsm import Ticket
from helpdesk.models.org import Account
from helpdesk.services.integration.external_expiry import remove_expired_access


@pytest.fixture
def expiring(external: External) -> External:
    """Alice holds a resource until one day from now."""
    external.hold()
    external.owner.execute(
        update(GroupMembership).values(expires_at=external.clock.now() + timedelta(days=1))
    )
    external.owner.commit()
    return external


def sweep(external: External) -> None:
    remove_expired_access(
        external.rc.session_factory,
        external.clock,
        external.operations,
        external.policy,
        lambda: None,
    )


def test_it_is_removed_over_there_once_its_time_ran_out(expiring: External) -> None:
    sweep(expiring)
    assert GRANT_GROUP in expiring.remote.groups

    expiring.clock.advance(timedelta(days=1))
    sweep(expiring)
    sweep(expiring)

    assert expiring.directory.writes == ["remove_from_group"]
    assert GRANT_GROUP not in expiring.remote.groups
    assert expiring.groups() == {}
    (row,) = expiring.audits("access.expire")
    assert (row.actor_type, row.outcome) == ("system", "success")
    assert expiring.audits("access.revoke") == []
    assert expiring.tickets() == []


def test_an_unconfirmed_removal_is_finished_by_the_worker(expiring: External) -> None:
    expiring.clock.advance(timedelta(days=1))
    expiring.directory.failures["remove_from_group"] = TemporaryDirectoryError("bận")
    sweep(expiring)
    assert expiring.groups() == {GRANT_GROUP: "self_service"}

    expiring.directory.failures.clear()
    expiring.work()

    assert expiring.groups() == {}
    assert len(expiring.audits("access.expire")) == 1


def test_a_failure_files_one_ticket_and_is_tried_again_once_that_is_resolved(
    expiring: External,
) -> None:
    expiring.clock.advance(timedelta(days=1))
    expiring.directory.failures["remove_from_group"] = DirectoryRejectedError("không cho phép")
    sweep(expiring)
    sweep(expiring)

    (ticket,) = expiring.tickets()
    assert expiring.alice.code in ticket.subject
    assert GRANT_GROUP in expiring.groups()

    expiring.directory.failures.clear()
    expiring.owner.execute(
        update(Ticket).values(status="resolved", resolved_at=expiring.clock.now())
    )
    expiring.owner.commit()
    sweep(expiring)
    assert expiring.groups() == {}


def test_a_privileged_account_is_left_to_an_admin_with_one_ticket(expiring: External) -> None:
    expiring.owner.execute(
        update(Account).where(Account.employee_id == expiring.alice.id).values(is_privileged=True)
    )
    expiring.owner.commit()
    expiring.clock.advance(timedelta(days=1))

    sweep(expiring)
    sweep(expiring)

    assert expiring.directory.writes == []
    assert [row.state for row in expiring.rows(ExternalOperation)] == ["manual"]
    (ticket,) = expiring.tickets()
    assert (ticket.assigned_group, ticket.requester_id) == ("IT_ADMIN", None)
