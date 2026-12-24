"""The one place that joins Core and Agent 67 (ADR-022): in one process, or over HTTP when
``AGENT_BASE_URL`` is set, and in one database or two. Only the server, the command line and the
evaluation harness import it."""

import string
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace

from sqlalchemy import Engine

from agent67.bootstrap import open_configured_agent
from agent67.llm.model_check import check_configured_model
from agent67.models.schema import AGENT_TABLES
from agent67.models.schema import write_data_code as write_agent_data_code
from helpdesk import preflight
from helpdesk.chat.agent_http import HttpAgentClient
from helpdesk.chat.service import ChatService
from helpdesk.contract.agent_client import AgentClient
from helpdesk.contract.core_client import CoreClient
from helpdesk.core.config import DatabaseSide, Settings
from helpdesk.core.db import make_engine, make_session_factory
from helpdesk.core.rng import SystemRng
from helpdesk.core.run_context import AgentRunContext, RunContext
from helpdesk.gateway.core_client import InProcessCoreClient
from helpdesk.gateway.tools.registry import ToolRegistry
from helpdesk.gateway.toolset import build_registry
from helpdesk.gateway.turns import OpenTurns
from helpdesk.models import schema
from helpdesk.models.schema import CORE_TABLES
from helpdesk.policy.engine import PolicyEngine
from helpdesk.wire import client, protocol

# The tables of one database that holds everything
TABLES = (CORE_TABLES, AGENT_TABLES)
_DATA_CODE_LENGTH = 32


@dataclass(frozen=True)
class Wiring:
    """Core's two halves of the boundary for one process: what Agent 67 calls (``core``), and
    the chat service that calls Agent 67 once it is built (``chat``)."""

    core: CoreClient
    chat: Callable[[AgentClient], ChatService]


def wire(rc: RunContext, registry: ToolRegistry | None = None) -> Wiring:
    policy = PolicyEngine(rc.clock)
    # A generator of its own: a turn id never reaches the database, and drawing it from the
    # run's seeded one would shift the codes and passwords a seeded run produces.
    turns = OpenTurns(rc.settings.app_secret_key.get_secret_value(), rc.clock, SystemRng())
    core = InProcessCoreClient(rc, registry or build_registry(), policy, turns)
    return Wiring(core, lambda agent: ChatService(rc, agent, policy, turns, core_client=core))


@contextmanager
def open_chat(rc: RunContext) -> Iterator[ChatService]:
    """The chat service over the assistant the settings name. In this process it is a real
    agent, which calls the configured LLM; over HTTP the other service need not be up yet."""
    if rc.settings.agent_base_url:
        with _open_remote_agent(rc) as agent:
            yield wire(rc).chat(agent)
        return
    check_configured_model(rc.settings)
    with _agent_run_context(rc) as agent_rc:
        with agent_rc.engine.connect() as connection:
            if problem := preflight.revision_problem(connection, AGENT_TABLES):
                raise preflight.NotReadyError(problem)
        wiring = wire(rc)
        with open_configured_agent(agent_rc, wiring.core) as agent:
            yield wiring.chat(agent)


@contextmanager
def _agent_run_context(rc: RunContext) -> Iterator[AgentRunContext]:
    """``rc`` itself, or the same on the database of Agent 67 when it has its own."""
    if not rc.settings.agent_db_name:
        yield rc
        return
    engine = make_engine(rc.settings, side=DatabaseSide.AGENT)
    try:
        yield replace(rc, engine=engine, session_factory=make_session_factory(engine))
    finally:
        engine.dispose()


@contextmanager
def _open_remote_agent(rc: RunContext) -> Iterator[HttpAgentClient]:
    http = client.open_http(
        rc.settings.agent_base_url,
        rc.settings.internal_api_key.get_secret_value(),
        read_timeout=protocol.STREAM_SILENCE_SECONDS,
    )
    with http:
        yield HttpAgentClient(client.ServiceClient(http), lambda: schema.read_data_code(rc.engine))


def create_template(
    settings: Settings, database: str, *, populate: Callable[[Engine, Engine], None]
) -> None:
    """The template that evaluation runs clone. A run is one process on one database, whatever
    ``AGENT_DB_NAME`` says."""
    merged = settings.model_copy(update={"agent_db_name": ""})
    schema.create_template(
        merged, database, TABLES, populate=lambda engine: populate(engine, engine)
    )


def reset_databases(
    settings: Settings, database: str, *, populate: Callable[[Engine, Engine], None]
) -> None:
    """Drop and rebuild ``database``, and the database of Agent 67 when it has its own: the two
    are only ever rebuilt together, because Agent 67 keeps its history by conversation number.
    ``populate`` gets owner engines for Core's tables and for those of Agent 67."""
    apart = bool(settings.agent_db_name)
    agent_database = settings.agent_db_name or database
    schema.reset_database(settings, database, (CORE_TABLES,) if apart else TABLES)
    if apart:
        schema.reset_database(settings, agent_database, (AGENT_TABLES,), side=DatabaseSide.AGENT)
    core_engine = make_engine(settings, role="owner", database=database)
    agent_engine = make_engine(
        settings, role="owner", database=agent_database, side=DatabaseSide.AGENT
    )
    try:
        populate(core_engine, agent_engine)
        code = SystemRng().token(_DATA_CODE_LENGTH, string.ascii_letters + string.digits)
        schema.write_data_code(core_engine, code)
        write_agent_data_code(agent_engine, code)
    finally:
        core_engine.dispose()
        agent_engine.dispose()
