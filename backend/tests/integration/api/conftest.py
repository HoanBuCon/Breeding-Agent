import pytest
from api_support import ApiHarness, ApiWorld, build_api_world, build_harness
from company_rows import run_context
from sqlalchemy.engine import Engine

from helpdesk.agent.llm.fake import FAKE_MODEL
from helpdesk.core.clock import FrozenClock
from helpdesk.core.config import Settings
from helpdesk.core.rng import SeededRng
from helpdesk.core.run_context import RunContext


@pytest.fixture
def rc(
    settings: Settings, app_engine: Engine, frozen_clock: FrozenClock, seeded_rng: SeededRng
) -> RunContext:
    fake_model = settings.model_copy(update={"llm_model": FAKE_MODEL, "demo_mode": True})
    return run_context(fake_model, app_engine, frozen_clock, seeded_rng)


@pytest.fixture
def world(owner_session) -> ApiWorld:
    return build_api_world(owner_session)


@pytest.fixture
def api(rc: RunContext, world: ApiWorld) -> ApiHarness:
    """No scripted replies: for tests that never reach the model."""
    return build_harness(rc)
