"""How the row of an account changes, for every service that locks, opens or closes one.

Only field changes: no query, no policy check and no audit. The caller holds the row lock.
"""

from datetime import datetime

from helpdesk.core.security import hash_password
from helpdesk.models.enums import AccountStatus
from helpdesk.models.org import Account


def release_lock(account: Account) -> None:
    account.status = AccountStatus.ACTIVE.value
    account.lock_reason = None
    account.locked_until = None
    account.failed_login_count = 0


def set_password(account: Account, password: str, *, temporary: bool, now: datetime) -> None:
    """A ``temporary`` one must be changed at the next login. Moving ``password_changed_at`` ends
    the sessions opened before."""
    account.password_hash = hash_password(password)
    account.must_change_password = temporary
    account.password_changed_at = now


def disable(account: Account, now: datetime) -> None:
    account.status = AccountStatus.DISABLED.value
    account.disabled_at = now
    account.lock_reason = None
    account.locked_until = None
