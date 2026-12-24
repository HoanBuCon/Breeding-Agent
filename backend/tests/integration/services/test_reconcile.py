"""Access over there that nothing here explains is reported once (FR-IDP-12)."""

from external_rows import GRANT_GROUP, External
from sqlalchemy import select

from helpdesk.models.audit import AuditLog
from helpdesk.services.integration.reconcile import ADMIN_FINDING, FOUND_ACTION, reconcile


def run(external: External) -> list[tuple[str, str]]:
    return reconcile(external.rc.session_factory, external.clock, external.directory, lambda: None)


def reported(external: External) -> int:
    external.owner.expire_all()
    query = select(AuditLog).where(AuditLog.action == FOUND_ACTION)
    return len(external.owner.scalars(query).all())


def test_a_group_added_by_hand_is_reported_once_and_left_alone(external: External) -> None:
    username = external.account().username
    external.remote.groups.add(GRANT_GROUP)
    external.directory.administrators = frozenset({"mot.quan.tri"})

    assert run(external) == [("mot.quan.tri", ADMIN_FINDING), (username, GRANT_GROUP)]
    # A later reading of the account copies the group here, still without a reason for it.
    external.unlock()
    assert run(external) == []
    assert reported(external) == 2
    assert GRANT_GROUP in external.remote.groups

    external.remote.groups.discard(GRANT_GROUP)
    run(external)
    external.remote.groups.add(GRANT_GROUP)
    assert run(external) == [(username, GRANT_GROUP)]


def test_what_a_grant_under_way_is_adding_is_not_reported(external: External) -> None:
    external.directory.hook = lambda operation, _user, phase: (
        found.extend(run(external)) if (operation, phase) == ("add_to_group", "after") else None
    )
    found: list[tuple[str, str]] = []

    external.grant()

    assert found == []
    assert run(external) == []
