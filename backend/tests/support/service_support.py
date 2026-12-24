"""The boundary between Core and Agent 67 with a scripted model, in either form, over two
databases: ``in_process`` joins them by calls, ``http`` by the internal API over in-memory ASGI."""

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from api_support import ORIGIN
from fastapi.testclient import TestClient
from graph_support import FAST_RETRY, PRICES
from pydantic import SecretStr
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from agent67.api import AgentService, LazyRuntime, create_agent_app
from agent67.core_http import HttpCoreClient
from agent67.doc_qa import DocQa
from agent67.knowledge.ingest import ingest_knowledge
from agent67.llm.fake import FAKE_MODEL, FakeProvider, Step, text_reply
from agent67.models.schema import read_data_code
from agent67.runtime import AgentRuntime, build_runtime, metered_provider
from helpdesk.api.app import create_app
from helpdesk.api.config import ApiSettings
from helpdesk.api.deps import AppCore
from helpdesk.api.hub import EventHub
from helpdesk.assembly import wire
from helpdesk.chat.agent_http import HttpAgentClient
from helpdesk.chat.service import ChatService
from helpdesk.contract.agent_client import AgentClient
from helpdesk.contract.core_client import CoreClient
from helpdesk.core.clock import Clock, FrozenClock
from helpdesk.core.config import Settings
from helpdesk.core.db import make_session_factory
from helpdesk.core.rng import SeededRng
from helpdesk.core.run_context import AgentRunContext, RunContext
from helpdesk.models import schema
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.people.directory import reference_codes
from helpdesk.wire import client, protocol

SERVICE_KEY = "test-service-key-0123456789abcdef"


@dataclass
class Databases:
    """The two databases of one test run and their application and owner engines."""

    settings: Settings  # names both, with the passwords of the roles of Agent 67
    core: Engine
    core_owner: Engine
    agent: Engine
    agent_owner: Engine


@dataclass
class Boundary:
    chat: ChatService
    agent: AgentClient
    model: FakeProvider
    rc: RunContext
    agent_rc: AgentRunContext
    # Over HTTP only: the two applications
    core_http: TestClient | None = None
    agent_http: TestClient | None = None


def answered_from(agent_rc: AgentRunContext, answer: str, ref: str) -> DocQa:
    """A document subgraph whose model answers with one citation."""
    draft = {"status": "answered", "answer": answer, "citations": [ref], "missing": []}
    return DocQa(FakeProvider([text_reply(json.dumps(draft, ensure_ascii=False))]), agent_rc)


def document_ingest(databases: Databases, folder: Path, *, clock: Clock) -> None:
    """Ingest into the database of Agent 67 with the reference codes of Core."""
    with Session(databases.core_owner) as session:
        departments, employees = reference_codes(session)
    with Session(databases.agent_owner) as session, session.begin():
        ingest_knowledge(
            session, folder, clock=clock, department_codes=departments, employee_codes=employees
        )


def http_client(app: Any, key: str | None = SERVICE_KEY) -> TestClient:
    """A test client is an ``httpx.Client`` to the callers, though its stubs say otherwise."""
    headers = {} if key is None else {protocol.KEY_HEADER: key}
    return TestClient(app, base_url="http://service", headers=headers)


def open_boundary(
    form: str,
    databases: Databases,
    checkpointer: Any,
    clock: FrozenClock,
    rng: SeededRng,
    script: Iterable[Step],
    *,
    doc_qa: Callable[[AgentRunContext], DocQa] | None = None,
) -> Boundary:
    settings = databases.settings.model_copy(
        update={
            "llm_model": FAKE_MODEL,
            "llm_daily_budget_usd": 100.0,
            "demo_mode": False,
            "internal_api_key": SecretStr(SERVICE_KEY),
            "agent_base_url": "http://agent67" if form == "http" else "",
        }
    )
    sessions = make_session_factory(databases.core)
    rc = RunContext(settings, databases.core, sessions, clock, rng)
    agent_sessions = make_session_factory(databases.agent)
    agent_rc = AgentRunContext(settings, databases.agent, agent_sessions, clock, rng)
    model = FakeProvider(script)
    metered = metered_provider(agent_rc, model, PRICES)

    def build(core: CoreClient) -> AgentRuntime:
        return build_runtime(
            agent_rc,
            core=core,
            metered=metered,
            checkpointer=checkpointer,
            retry_policy=FAST_RETRY,
            doc_qa=None if doc_qa is None else doc_qa(agent_rc),
        )

    wiring = wire(rc)
    if form == "in_process":
        agent = build(wiring.core)
        return Boundary(wiring.chat(agent), agent, model, rc, agent_rc)

    remote_core: list[CoreClient] = []

    def data_code() -> str | None:
        with agent_sessions() as session:
            return read_data_code(session)

    agent_app = create_agent_app(
        AgentService(SERVICE_KEY, LazyRuntime(lambda: build(remote_core[0])), data_code)
    )
    agent_http = http_client(agent_app)
    remote_agent = HttpAgentClient(
        client.ServiceClient(agent_http),  # pyright: ignore[reportArgumentType]
        lambda: schema.read_data_code(databases.core),
    )
    chat = wiring.chat(remote_agent)
    portal = AppCore(
        rc=rc,
        chat=chat,
        api=ApiSettings(cors_origins=[ORIGIN]),
        hub=EventHub(),
        policy=PolicyEngine(clock),
    )
    core_http = http_client(create_app(portal))
    remote_core.append(HttpCoreClient(client.ServiceClient(core_http)))  # pyright: ignore[reportArgumentType]
    return Boundary(
        chat, remote_agent, model, rc, agent_rc, core_http=core_http, agent_http=agent_http
    )
