"""Engine and session factories, per-transaction RLS variables and advisory locks.

Lock order, always: conversation lock (session level, held by the API) first, then the source
quota lock, then the employee quota lock, then row locks. Taking them in another order can
deadlock two services that share a source and an employee.
"""

import hashlib
import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from helpdesk.core.config import AgentSettings, DatabaseRole, DatabaseSide
from helpdesk.core.errors import DomainError

# Fixed advisory-lock namespaces (first key of the two-int form). Never reuse a value.
LOCK_NS_CONVERSATION = 1
LOCK_NS_EMPLOYEE_QUOTA = 2
LOCK_NS_SOURCE_QUOTA = 3
LOCK_NS_WORKER = 4

_INT4_MAX = 2**31 - 1
# There is one worker per database (FR-PLT-05).
_WORKER_KEY = {"ns": LOCK_NS_WORKER, "id": 1}

logger = logging.getLogger(__name__)


class LockTimeoutError(DomainError):
    def __init__(self, message: str) -> None:
        super().__init__("conversation_busy", message)


def make_engine(
    settings: AgentSettings,
    *,
    role: DatabaseRole = "app",
    database: str | None = None,
    side: DatabaseSide = DatabaseSide.CORE,
    **kwargs: Any,
) -> Engine:
    """Engine for one role. Parameters are hidden from error messages and logs."""
    kwargs.setdefault("pool_pre_ping", True)
    kwargs.setdefault("hide_parameters", True)
    return create_engine(settings.db_url(role, database, side=side), **kwargs)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)


def set_rls_context(
    target: Session | Connection,
    *,
    authenticated: bool,
    department: str | None,
    role: str | None,
) -> None:
    """Set the variables read by the row-level security policies, for this transaction only.

    ``set_config(..., true)`` is the bound-parameter form of ``SET LOCAL``. None becomes '' and
    the policies treat '' like a missing value.
    """
    target.execute(
        text(
            "SELECT set_config('app.authenticated', :authenticated, true), "
            "set_config('app.department', :department, true), "
            "set_config('app.role', :role, true)"
        ),
        {
            "authenticated": "true" if authenticated else "false",
            "department": department or "",
            "role": role or "",
        },
    )


def _int4(value: int, what: str) -> int:
    if not 0 <= value <= _INT4_MAX:
        raise ValueError(f"{what} {value} does not fit the two-int advisory lock key")
    return value


@contextmanager
def conversation_lock(
    engine: Engine,
    conversation_id: int,
    *,
    timeout: float | None = None,
    poll_interval: float = 0.05,
) -> Iterator[None]:
    """Hold the session-level advisory lock of a conversation for the whole ``with`` body.

    The lock lives on its own connection, taken outside any transaction, so it survives the
    commits of the work done inside (ADR-017 item 4). ``timeout`` is in seconds: None waits
    forever, otherwise ``LockTimeoutError`` is raised when it cannot be taken in time.
    """
    key = (LOCK_NS_CONVERSATION, _int4(conversation_id, "conversation id"))
    conn = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
    held = False
    try:
        if timeout is None:
            conn.execute(text("SELECT pg_advisory_lock(:ns, :id)"), {"ns": key[0], "id": key[1]})
            held = True
        else:
            deadline = time.monotonic() + timeout
            while not held:
                held = bool(
                    conn.execute(
                        text("SELECT pg_try_advisory_lock(:ns, :id)"), {"ns": key[0], "id": key[1]}
                    ).scalar()
                )
                if not held:
                    if time.monotonic() >= deadline:
                        raise LockTimeoutError(
                            f"conversation {conversation_id} is being processed already"
                        )
                    time.sleep(poll_interval)
        yield
    finally:
        released = not held
        if held:
            try:
                released = bool(
                    conn.execute(
                        text("SELECT pg_advisory_unlock(:ns, :id)"), {"ns": key[0], "id": key[1]}
                    ).scalar()
                )
            except Exception:
                released = False
        if not released:
            # Never hand a connection that may still hold the lock back to the pool.
            conn.invalidate()
        conn.close()


def other_application_sessions(connection: Connection, application_role: str) -> int:
    """Connections of the application role to this database, apart from the worker lock: a
    running API keeps some in its pool once it has checked the database at startup."""
    count = connection.execute(
        text(
            "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
            "AND usename = :role AND pid NOT IN (SELECT pid FROM pg_locks WHERE locktype = "
            "'advisory' AND classid = :ns AND objid = :id AND objsubid = 2)"
        ),
        {"role": application_role, **_WORKER_KEY},
    ).scalar_one()
    return int(count)


class WorkerLock:
    """Session-level advisory lock of the worker, on a connection of its own."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine
        self._connection: Connection | None = None

    def try_acquire(self) -> bool:
        """Take the lock without waiting; False when another session holds it."""
        self.release()
        connection = self._engine.connect().execution_options(isolation_level="AUTOCOMMIT")
        self._connection = connection
        taken = connection.execute(
            text("SELECT pg_try_advisory_lock(:ns, :id)"), _WORKER_KEY
        ).scalar()
        if not taken:
            self.release()
        return bool(taken)

    def is_held(self) -> bool:
        """Ask the server. A connection that reconnected by itself answers no."""
        if self._connection is None:
            return False
        try:
            return (
                self._connection.execute(
                    text(
                        "SELECT 1 FROM pg_locks WHERE locktype = 'advisory' AND granted "
                        "AND pid = pg_backend_pid() AND classid = :ns AND objid = :id "
                        "AND objsubid = 2"
                    ),
                    _WORKER_KEY,
                ).first()
                is not None
            )
        except SQLAlchemyError:
            logger.warning("could not confirm the worker lock", exc_info=True)
            return False

    def release(self) -> None:
        """Give up the lock and its connection; safe to call when nothing is held."""
        connection, self._connection = self._connection, None
        if connection is None:
            return
        try:
            connection.execute(text("SELECT pg_advisory_unlock(:ns, :id)"), _WORKER_KEY)
        except SQLAlchemyError:
            # Closing the session below releases the lock on the server.
            logger.warning("could not unlock the worker lock", exc_info=True)
        finally:
            # Never hand a connection that may still hold the lock back to the pool.
            connection.invalidate()
            connection.close()


def lock_employee_quota(session: Session, employee_id: int) -> None:
    """Serialise count-then-write quota checks of one employee until the transaction ends."""
    session.execute(
        text("SELECT pg_advisory_xact_lock(:ns, :id)"),
        {"ns": LOCK_NS_EMPLOYEE_QUOTA, "id": _int4(employee_id, "employee id")},
    )


def lock_source_quota(session: Session, source_key: str) -> None:
    """Serialise count-then-write OTP quota checks of one request source until the transaction
    ends, so two conversations of the same source cannot both pass the limit. Take it before
    ``lock_employee_quota``. Different sources can share a lock key; that only costs waiting."""
    digest = hashlib.sha256(source_key.encode()).digest()
    key = int.from_bytes(digest[:4], "big") & _INT4_MAX
    session.execute(
        text("SELECT pg_advisory_xact_lock(:ns, :id)"), {"ns": LOCK_NS_SOURCE_QUOTA, "id": key}
    )


def lock_text_key(session: Session, key: str) -> None:
    """Serialise work on one named thing until the transaction ends. Uses the single 64-bit key
    form, a separate space from the two-int namespaces above; ``key`` starts with its purpose."""
    session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": key})


def database_text(text: str) -> str:
    """``text`` without NUL, which PostgreSQL text and JSONB cannot hold."""
    return text.replace("\x00", "")
