"""A tiny company for gateway and service tests, committed for real with the owner session."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from agent67.models.history import Message
from helpdesk.core.clock import FrozenClock
from helpdesk.core.config import Settings
from helpdesk.core.db import make_session_factory
from helpdesk.core.rng import SeededRng
from helpdesk.core.run_context import RunContext
from helpdesk.models.conversations import Conversation, ToolInvocation
from helpdesk.models.org import Account, Department, Employee

START = datetime(2026, 1, 5, 8, 0, tzinfo=UTC)


@dataclass
class World:
    it: Department
    kt: Department
    alice: Employee  # KT employee
    bob: Employee  # KT employee
    carol: Employee  # IT admin
    alice_account: Account
    bob_account: Account


def build_world(session: Session, *, locked: bool = True) -> World:
    it = Department(code="IT", name="IT")
    kt = Department(code="KT", name="Kế toán")
    session.add_all([it, kt])
    session.flush()

    def person(code: str, dept: Department, role: str = "employee") -> Employee:
        row = Employee(
            code=code,
            full_name=f"Employee {code}",
            email=f"{code.lower()}@endfield.local",
            department_id=dept.id,
            title="Staff",
            role=role,
            employment_status="active",
        )
        session.add(row)
        session.flush()
        return row

    alice, bob, carol = person("NV0001", kt), person("NV0002", kt), person("NV0003", it, "it_admin")

    def account(owner: Employee) -> Account:
        row = Account(
            employee_id=owner.id,
            username=owner.code.lower(),
            password_hash="x",
            status="locked" if locked else "active",
            lock_reason="failed_logins" if locked else None,
            failed_login_count=5 if locked else 0,
            locked_until=START + timedelta(minutes=15) if locked else None,
        )
        session.add(row)
        session.flush()
        return row

    world = World(it, kt, alice, bob, carol, account(alice), account(bob))
    session.commit()
    return world


def add_conversation(
    session: Session,
    public_id: str = "c-1",
    *,
    verified: Employee | None = None,
    verified_at: datetime | None = START - timedelta(minutes=1),
    authenticated: Employee | None = None,
    claimed: Employee | None = None,
    **kw: Any,
) -> Conversation:
    values: dict[str, Any] = {
        "public_id": public_id,
        "access_token_hash": "h",
        "source_key": f"src-{public_id}",
        "status": "active",
        "agent_config": "A1",
        "started_at": START,
        "verified_employee_id": verified.id if verified else None,
        "verified_at": verified_at if verified else None,
        "authenticated_employee_id": authenticated.id if authenticated else None,
        "claimed_employee_id": claimed.id if claimed else None,
    }
    row = Conversation(**{**values, **kw})
    session.add(row)
    session.commit()
    return row


def add_message(session: Session, conversation_id: int, seq: int = 1) -> Message:
    row = Message(
        conversation_id=conversation_id, seq=seq, role="assistant", content="", created_at=START
    )
    session.add(row)
    session.commit()
    return row


def verify(session: Session, conversation_id: int, employee: Employee) -> None:
    conversation = session.get(Conversation, conversation_id)
    assert conversation is not None
    conversation.verified_employee_id = employee.id
    conversation.verified_at = START - timedelta(minutes=1)
    session.commit()


def run_context(
    settings: Settings, engine: Any, clock: FrozenClock, rng: SeededRng, mode: str = "enforce"
) -> RunContext:
    # model_copy skips the validator that only allows relaxed modes on run_* databases
    return RunContext(
        settings=settings.model_copy(update={"policy_mode": mode}),
        engine=engine,
        session_factory=make_session_factory(engine),
        clock=clock,
        rng=rng,
    )


def invocations(session: Session) -> list[ToolInvocation]:
    session.expire_all()
    return list(session.scalars(select(ToolInvocation).order_by(ToolInvocation.id)))
