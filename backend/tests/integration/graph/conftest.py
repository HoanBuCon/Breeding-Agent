import uuid

import pytest
from company_rows import add_conversation, build_world, run_context
from sqlalchemy.engine import Engine

from helpdesk.agent.llm.fake import FAKE_MODEL
from helpdesk.core.clock import FrozenClock
from helpdesk.core.config import Settings
from helpdesk.core.rng import SeededRng
from helpdesk.core.run_context import RunContext
from helpdesk.models.conversations import Conversation


@pytest.fixture
def rc(
    settings: Settings, app_engine: Engine, frozen_clock: FrozenClock, seeded_rng: SeededRng
) -> RunContext:
    fake_model = settings.model_copy(update={"llm_model": FAKE_MODEL, "demo_mode": False})
    return run_context(fake_model, app_engine, frozen_clock, seeded_rng)


@pytest.fixture
def world(owner_session):
    return build_world(owner_session, locked=True)


@pytest.fixture
def conversation(owner_session, world) -> Conversation:
    # Checkpoints outlive the per-test truncation, so thread ids must never repeat.
    return add_conversation(owner_session, uuid.uuid4().hex)
