"""The one place where Core and Agent 67 are put together in one process (ADR-022). Only the
server, the command line and the evaluation harness import it."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from agent67.bootstrap import open_configured_agent
from agent67.llm.model_check import check_configured_model
from agent67.models.schema import AGENT_TABLES
from helpdesk import preflight
from helpdesk.chat.service import ChatService
from helpdesk.contract.agent_client import AgentClient
from helpdesk.contract.core_client import CoreClient
from helpdesk.core.rng import SystemRng
from helpdesk.core.run_context import RunContext
from helpdesk.gateway.core_client import InProcessCoreClient
from helpdesk.gateway.tools.registry import ToolRegistry
from helpdesk.gateway.toolset import build_registry
from helpdesk.gateway.turns import OpenTurns
from helpdesk.models.schema import CORE_TABLES
from helpdesk.policy.engine import PolicyEngine

TABLES = (CORE_TABLES, AGENT_TABLES)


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
    return Wiring(core, lambda agent: ChatService(rc, agent, policy, turns))


@contextmanager
def open_chat(rc: RunContext) -> Iterator[ChatService]:
    """The chat service over a real agent, which calls the LLM named in the settings."""
    check_configured_model(rc.settings)
    with rc.engine.connect() as connection:
        if problem := preflight.revision_problem(connection, AGENT_TABLES):
            raise preflight.NotReadyError(problem)
    wiring = wire(rc)
    with open_configured_agent(rc, wiring.core) as agent:
        yield wiring.chat(agent)
