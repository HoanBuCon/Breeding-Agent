"""A company whose people can log in, and a test client of the API over a scripted model."""

import json
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from access_rows import (
    AccessWorld,
    add_person,
    agent_login_ctx,
    build_access_world,
    conversation_for,
)
from fastapi.testclient import TestClient
from graph_support import make_runtime
from sqlalchemy import select
from sqlalchemy.orm import Session
from ticket_rows import incident_draft, logged_in_ctx

from helpdesk.agent.llm.fake import FakeProvider
from helpdesk.agent.toolset import build_registry
from helpdesk.api.app import create_app
from helpdesk.api.config import ApiSettings
from helpdesk.api.deps import AppCore
from helpdesk.api.hub import EventHub
from helpdesk.api.security import CSRF_HEADER, CSRF_VALUE
from helpdesk.core.run_context import RunContext
from helpdesk.core.security import demo_phone_token, hash_password, hash_token
from helpdesk.models.enums import TicketStatus
from helpdesk.models.org import Account, Employee, RegisteredDevice
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.requests import access
from helpdesk.services.tickets import filing

PASSWORD = "Mat-khau-thu-nghiem-1"
ORIGIN = "http://localhost:5173"
_HASH = hash_password(PASSWORD)  # argon2 is slow: hash once for every account


@dataclass
class ApiWorld:
    access: AccessWorld
    dave: Employee  # IT agent, no password change pending

    @property
    def alice(self) -> Employee:
        return self.access.alice  # KT employee, manager Bob

    @property
    def bob(self) -> Employee:
        return self.access.bob  # head of KT

    @property
    def carol(self) -> Employee:
        return self.access.world.carol  # IT admin

    @property
    def owner(self) -> Employee:
        return self.access.owner  # KD employee, approver of the sensitive KD resources


def username_of(employee: Employee) -> str:
    return employee.code.lower()


def give_account(session: Session, employee: Employee, **values: Any) -> Account:
    """The employee's account with the shared test password; created when missing."""
    account = session.scalars(select(Account).where(Account.employee_id == employee.id)).first()
    if account is None:
        account = Account(employee_id=employee.id, username=username_of(employee), status="active")
        session.add(account)
    account.username = username_of(employee)
    account.password_hash = _HASH
    for field, value in values.items():
        setattr(account, field, value)
    session.flush()
    return account


def build_api_world(session: Session) -> ApiWorld:
    access = build_access_world(session)
    dave = add_person(session, "NV0201", access.world.it, role="it_agent")
    for employee in (access.alice, access.bob, access.world.carol, access.owner, dave):
        give_account(session, employee)
    session.commit()
    return ApiWorld(access, dave)


def add_phone(session: Session, employee: Employee, *, secret: str, registered_at) -> str:
    """A device with a phone page; returns its token."""
    token = demo_phone_token(secret, employee.code)
    session.add(
        RegisteredDevice(
            employee_id=employee.id,
            kind="phone",
            address="0900000000",
            is_active=True,
            registered_at=registered_at,
            phone_token_hash=hash_token(token),
        )
    )
    session.commit()
    return token


class ApiClient:
    """One browser: its own cookies, and the header the API requires on changes."""

    def __init__(self, app: Any, ip: str = "testclient") -> None:
        self.http = TestClient(
            app,
            client=(ip, 50000),
            raise_server_exceptions=False,
            headers={CSRF_HEADER: CSRF_VALUE},
            base_url="http://testserver",
        )

    def login(self, employee: Employee, password: str = PASSWORD):
        return self.http.post(
            "/api/auth/login", json={"username": username_of(employee), "password": password}
        )

    def post(self, path: str, body: dict[str, Any] | None = None, **kw: Any):
        return self.http.post(f"/api{path}", json=body, **kw)

    def get(self, path: str, **kw: Any):
        return self.http.get(f"/api{path}", **kw)


class RecordingHub(EventHub):
    """A hub that also keeps what was published, to check what a turn announces."""

    def __init__(self) -> None:
        super().__init__()
        self.published: list[tuple[str, dict[str, Any]]] = []

    def publish(self, public_id: str, event: dict[str, Any]) -> None:
        self.published.append((public_id, event))
        super().publish(public_id, event)


@dataclass
class ApiHarness:
    app: Any
    core: AppCore
    fake: FakeProvider

    def browser(self, ip: str = "testclient") -> ApiClient:
        return ApiClient(self.app, ip)

    def browser_of(self, employee: Employee) -> ApiClient:
        browser = self.browser()
        response = browser.login(employee)
        assert response.status_code == 200, response.text
        return browser


def build_harness(
    rc: RunContext,
    script: Iterable[Any] = (),
    *,
    demo_mode: bool = True,
    api_settings: dict[str, Any] | None = None,
    hub: EventHub | None = None,
) -> ApiHarness:
    settings = rc.settings.model_copy(update={"demo_mode": demo_mode})
    rc = RunContext(settings, rc.engine, rc.session_factory, rc.clock, rc.rng)
    registry = build_registry()
    tools = [spec for name in registry.names() if (spec := registry.get(name)) is not None]
    runtime, fake = make_runtime(rc, script, tools)
    api = ApiSettings(
        cors_origins=[ORIGIN],
        sse_max_seconds=0.6,
        sse_poll_seconds=0.05,
        **(api_settings or {}),
    )
    runtime.lock_timeout = api.conversation_lock_timeout_seconds
    core = AppCore(
        rc=rc, runtime=runtime, api=api, hub=hub or EventHub(), policy=PolicyEngine(rc.clock)
    )
    return ApiHarness(create_app(core), core, fake)


JUSTIFICATION = "Cần xem hợp đồng để chuẩn bị báo giá cho khách."


@dataclass
class FiledRequest:
    public_id: str
    approval_number: str
    ticket_number: str


def file_access_request(
    rc: RunContext,
    owner_session: Session,
    world: ApiWorld,
    *,
    public_id: str = "c-1",
    requester: Employee | None = None,
) -> FiledRequest:
    """Alice (or ``requester``) asks, in their own conversation, for a sensitive resource; the
    owner must approve."""
    asker = requester or world.alice
    conversation = conversation_for(owner_session, asker, public_id)
    with rc.session_factory() as session:
        result = access.request_access(
            session,
            agent_login_ctx(asker, conversation),
            resource_code="KD-HOPDONG",
            justification=JUSTIFICATION,
            policy=PolicyEngine(rc.clock),
            clock=rc.clock,
        )
        session.commit()
    assert result.data["result"] == "pending_approval", result
    return FiledRequest(public_id, result.data["approval_number"], result.data["ticket_number"])


def add_resolved_ticket(rc: RunContext, requester: Employee) -> str:
    """A ticket of ``requester`` resolved now; returns its number."""
    ctx = logged_in_ctx(requester.id, None)
    with rc.session_factory() as session:
        ticket, _ = filing.open_ticket(
            session, ctx, incident_draft(), clock=rc.clock, status=TicketStatus.RESOLVED
        )
        session.commit()
        return ticket.number


def add_ticket(rc: RunContext, requester: Employee, **draft_values: Any) -> str:
    """A ticket of ``requester`` (an incident by default); returns its number."""
    ctx = logged_in_ctx(requester.id, None)
    with rc.session_factory() as session:
        ticket, _ = filing.open_ticket(session, ctx, incident_draft(**draft_values), clock=rc.clock)
        session.commit()
        return ticket.number


def parse_stream(text: str) -> list[tuple[str, dict]]:
    found = []
    name = None
    for line in text.splitlines():
        if line.startswith("event: "):
            name = line[len("event: ") :]
        elif line.startswith("data: "):
            found.append((name or "message", json.loads(line[len("data: ") :])))
    return found


def read_stream(browser, public_id, query: str = "", **headers) -> str:
    url = f"/api/conversations/{public_id}/events{query}"
    with browser.http.stream("GET", url, headers=headers) as r:
        assert r.status_code == 200
        return "".join(r.iter_text())


def decide(api, world, number, approve=True):
    return api.browser_of(world.owner).post(
        f"/approvals/{number}/decision", {"approve": approve, "note": "ok"}
    )
