import pytest
from company_rows import run_context
from sqlalchemy import Engine

from helpdesk.agent.gateway import ToolGateway
from helpdesk.agent.tools.account import ACCOUNT_TOOLS
from helpdesk.agent.tools.registry import ToolRegistry
from helpdesk.core.clock import FrozenClock
from helpdesk.core.config import Settings
from helpdesk.core.rng import SeededRng
from helpdesk.core.run_context import RunContext
from helpdesk.policy.engine import PolicyEngine


@pytest.fixture
def rc(
    settings: Settings, app_engine: Engine, frozen_clock: FrozenClock, seeded_rng: SeededRng
) -> RunContext:
    return run_context(settings, app_engine, frozen_clock, seeded_rng)


@pytest.fixture
def gateway(rc: RunContext) -> ToolGateway:
    return ToolGateway(rc, ToolRegistry(ACCOUNT_TOOLS), PolicyEngine(rc.clock))
