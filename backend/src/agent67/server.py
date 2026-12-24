"""Agent 67 as a service of its own: ``uvicorn agent67.server:app`` (SERVICE_SPLIT section 5).

Its settings hold no secret of Core. It starts without Core; the first request that needs the
graph asks Core for its tool list.
"""

from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import FastAPI

from agent67.api import AgentService, LazyRuntime, create_agent_app
from agent67.bootstrap import open_agent_parts
from agent67.core_http import HttpCoreClient
from agent67.llm.model_check import check_configured_model
from agent67.models.schema import AGENT_TABLES, read_data_code
from helpdesk.core.clock import SystemClock
from helpdesk.core.config import AgentSettings, DatabaseSide, is_web_address
from helpdesk.core.db import make_engine, make_session_factory
from helpdesk.core.errors import DomainError
from helpdesk.core.logging import configure_logging
from helpdesk.core.rng import SystemRng
from helpdesk.core.run_context import AgentRunContext
from helpdesk.core.table_group import revision_problem
from helpdesk.wire import client, protocol


def _settings() -> AgentSettings:
    settings = AgentSettings().without_core_database()
    problems = []
    if not settings.internal_api_key.get_secret_value():
        problems.append("thiếu INTERNAL_API_KEY")
    if not is_web_address(settings.core_base_url):
        problems.append("CORE_BASE_URL không phải địa chỉ http hoặc https")
    if problems:
        raise DomainError("not_ready", "Agent 67: " + "; ".join(problems))
    return settings


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    settings = _settings()
    key = settings.internal_api_key.get_secret_value()
    async with AsyncExitStack() as stack:
        engine = make_engine(settings, side=DatabaseSide.AGENT)
        stack.callback(engine.dispose)
        with engine.connect() as connection:
            if problem := revision_problem(connection, AGENT_TABLES):
                raise DomainError("not_ready", problem)
        check_configured_model(settings)
        rc = AgentRunContext(
            settings=settings,
            engine=engine,
            session_factory=make_session_factory(engine),
            clock=SystemClock(),
            rng=SystemRng(),
        )
        http = client.open_http(
            settings.core_base_url, key, read_timeout=protocol.CORE_CALL_TIMEOUT_SECONDS
        )
        stack.callback(http.close)
        core = HttpCoreClient(client.ServiceClient(http))
        build = stack.enter_context(open_agent_parts(rc))

        def data_code() -> str | None:
            with rc.session_factory() as session:
                return read_data_code(session)

        app.state.service = AgentService(key, LazyRuntime(lambda: build(core)), data_code)
        yield


app = create_agent_app(lifespan=_lifespan)
