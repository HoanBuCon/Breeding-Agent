"""The copy of the accounts and group memberships of an external account system (ADR-021).

The external system owns enabled, lock after wrong passwords, the pending password change and the
groups. The security hold, the privileged flag and why something was granted stay here.
"""

from collections.abc import Collection
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from helpdesk.core.clock import Clock
from helpdesk.core.directory import DirectoryAccount
from helpdesk.models.access import Group, GroupMembership
from helpdesk.models.enums import AccountStatus, GrantedVia, LockReason
from helpdesk.models.org import Account


def refresh_copy(
    session: Session,
    clock: Clock,
    account_id: int,
    found: DirectoryAccount,
    *,
    read_at: datetime,
    unrecorded_groups: Collection[str] = (),
    leaving_groups: Collection[str] = (),
) -> None:
    """Make the account row and its memberships say what was just read. The account row is locked
    here. A membership recorded after ``read_at`` is kept: the reading is older.
    ``unrecorded_groups`` are those an unfinished operation is adding: its completion records the
    membership with its origin. ``leaving_groups`` are those an unfinished operation is
    removing:
    they stay until its completion has written the removal down."""
    account = session.scalars(
        select(Account)
        .where(Account.id == account_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    _copy_state(account, found, clock)
    _copy_groups(
        session,
        clock,
        account.id,
        found.groups,
        read_at=read_at,
        unrecorded=unrecorded_groups,
        leaving=leaving_groups,
    )
    session.flush()


def _copy_state(account: Account, found: DirectoryAccount, clock: Clock) -> None:
    account.must_change_password = found.must_change_password
    # A held account is disabled over there, and only an administrator ends the hold.
    if account.lock_reason == LockReason.SECURITY_HOLD.value:
        return
    if not found.enabled:
        if account.status != AccountStatus.DISABLED.value:
            account.status = AccountStatus.DISABLED.value
            account.disabled_at = clock.now()
            account.lock_reason = None
            account.locked_until = None
        return
    account.disabled_at = None
    if found.locked_out:
        account.status = AccountStatus.LOCKED.value
        account.lock_reason = LockReason.FAILED_LOGINS.value
        return
    account.status = AccountStatus.ACTIVE.value
    account.lock_reason = None
    account.locked_until = None
    account.failed_login_count = 0


def _copy_groups(
    session: Session,
    clock: Clock,
    account_id: int,
    found: frozenset[str],
    *,
    read_at: datetime,
    unrecorded: Collection[str],
    leaving: Collection[str],
) -> None:
    """Groups this database does not know are ignored."""
    rows = session.execute(
        select(GroupMembership.id, GroupMembership.granted_at, Group.code)
        .join(Group, Group.id == GroupMembership.group_id)
        .where(GroupMembership.account_id == account_id)
    ).all()
    gone = [
        row.id
        for row in rows
        if row.code not in found and row.code not in leaving and row.granted_at <= read_at
    ]
    if gone:
        session.execute(delete(GroupMembership).where(GroupMembership.id.in_(gone)))
    missing = found - {row.code for row in rows} - set(unrecorded)
    for group_id in session.scalars(select(Group.id).where(Group.code.in_(missing))):
        session.add(
            GroupMembership(
                group_id=group_id,
                account_id=account_id,
                granted_at=clock.now(),
                granted_via=GrantedVia.DIRECTORY.value,
            )
        )
