"""The ASGI application. A server runs ``helpdesk.server:app``, which adds the assistant and the
adapters of external systems; this module knows only their interfaces.

``create_app()`` with no ``core`` builds the real thing at startup (database, then what
``open_chat`` opens). Tests pass an ``AppCore`` of their own and nothing is built.
"""

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractContextManager, AsyncExitStack, asynccontextmanager
from functools import partial
from importlib.metadata import version
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute

from helpdesk.api.config import ApiSettings
from helpdesk.api.deps import AppCore, Core
from helpdesk.api.errors import install_error_handlers
from helpdesk.api.external_sessions import ExternalSessions
from helpdesk.api.hub import EventHub
from helpdesk.api.internal import create_core_internal_app
from helpdesk.api.openapi import install_stream_schema
from helpdesk.api.routers import (
    access,
    approvals,
    audit,
    auth,
    conversations,
    demo,
    desk,
    events,
    external_login,
    people,
    phone,
    search,
    sync,
    tickets,
    trace,
)
from helpdesk.api.schemas.common import ErrorResponse, Health
from helpdesk.api.schemas.demo import DemoDocumentOut
from helpdesk.api.security import CSRF_HEADER, RequestIdMiddleware, verify_csrf
from helpdesk.api.web import FRONTEND_DIST, serve_frontend
from helpdesk.chat.service import ChatService
from helpdesk.core.config import IdentityProvider, Settings
from helpdesk.core.directory import DirectoryAdapter
from helpdesk.core.logging import configure_logging
from helpdesk.core.run_context import RunContext, build_run_context
from helpdesk.core.sign_in import SignInProvider
from helpdesk.jobs import run_ticket_lifecycle
from helpdesk.policy.engine import PolicyEngine
from helpdesk.preflight import NotReadyError, require_directory, require_portal, require_ready
from helpdesk.wire import protocol

logger = logging.getLogger(__name__)

API_PREFIX = "/api"
_ERROR_STATUSES = (401, 403, 404, 409, 422, 429)
_ALLOWED_HEADERS = ["Content-Type", CSRF_HEADER, "Last-Event-ID"]
_ALLOWED_METHODS = ["GET", "POST", "OPTIONS"]


def _operation_id(route: APIRoute) -> str:
    return route.operation_id or route.name


def _run_ticket_lifecycle_at_startup(core: AppCore) -> None:
    """FR-TKT-08 without a scheduler. A failure is logged and must not keep the API down."""
    try:
        run_ticket_lifecycle(core.rc, core.policy)
    except Exception:
        logger.exception("ticket lifecycle at startup failed")


DirectoryBuilder = Callable[[Settings], DirectoryAdapter | None]
SignInBuilder = Callable[[Settings], SignInProvider | None]
# Opens the chat service and the assistant behind it; the server passes it in, because this
# module knows nothing of Agent 67.
ChatOpener = Callable[[RunContext], AbstractContextManager[ChatService]]
# What puts the demo database back as it was, or None when this server is not the one to try.
DemoResetBuilder = Callable[[Settings], Callable[[], None] | None]
DocumentReader = Callable[[Settings], list[DemoDocumentOut]]


def _run_context(build_directory: DirectoryBuilder | None) -> RunContext:
    settings = Settings()  # pyright: ignore[reportCallIssue]
    directory = None if build_directory is None else build_directory(settings)
    require_directory(settings, directory is not None)
    return build_run_context(settings, directory=directory)


def _external_sessions(
    rc: RunContext, api: ApiSettings, build_sign_in: SignInBuilder | None
) -> ExternalSessions | None:
    if rc.settings.identity_provider is IdentityProvider.SIMULATED:
        return None
    provider = build_sign_in(rc.settings) if build_sign_in is not None else None
    if provider is None:
        raise NotReadyError(
            f"IDENTITY_PROVIDER={rc.settings.identity_provider}: tiến trình này không được dựng "
            "kèm đăng nhập qua hệ thống đó. Chạy API bằng helpdesk.server:app."
        )
    return ExternalSessions(
        provider,
        rc.clock,
        rc.rng,
        public_url=rc.settings.portal_public_url,
        max_age_seconds=api.session_max_age_seconds,
    )


def _serve_agent_callbacks(app: FastAPI, core: AppCore) -> None:
    """``/internal/v1`` exists only when Agent 67 is a service of its own."""
    settings = core.rc.settings
    if not settings.agent_base_url:
        return
    if core.chat.core_client is None:
        raise NotReadyError("AGENT_BASE_URL: tiến trình này không có phần để Agent 67 gọi lại.")
    key = settings.internal_api_key.get_secret_value()
    app.mount(protocol.MOUNT_PATH, create_core_internal_app(core.chat.core_client, key))


def _production_core_lifespan(
    api: ApiSettings,
    open_chat: ChatOpener | None = None,
    build_directory: DirectoryBuilder | None = None,
    build_sign_in: SignInBuilder | None = None,
    build_demo_reset: DemoResetBuilder | None = None,
    read_documents: DocumentReader | None = None,
):
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging()
        if open_chat is None:
            raise NotReadyError("Chạy API bằng helpdesk.server:app.")
        rc = _run_context(build_directory)
        async with AsyncExitStack() as stack:
            stack.callback(rc.close)
            require_ready(rc.engine, rc.settings)
            require_portal(rc.settings)
            external = _external_sessions(rc, api, build_sign_in)
            if external is not None:
                stack.callback(external.provider.close)
            chat = stack.enter_context(open_chat(rc))
            chat.lock_timeout = api.conversation_lock_timeout_seconds
            core = AppCore(
                rc=rc,
                chat=chat,
                api=api,
                hub=EventHub(),
                policy=PolicyEngine(rc.clock),
                external=external,
                reset_demo=build_demo_reset(rc.settings) if build_demo_reset else None,
                read_documents=partial(read_documents, rc.settings) if read_documents else None,
            )
            _run_ticket_lifecycle_at_startup(core)
            app.state.core = core
            _serve_agent_callbacks(app, core)
            yield

    return lifespan


def create_app(
    core: AppCore | None = None,
    *,
    web_dist: Path = FRONTEND_DIST,
    open_chat: ChatOpener | None = None,
    build_directory: DirectoryBuilder | None = None,
    build_sign_in: SignInBuilder | None = None,
    build_demo_reset: DemoResetBuilder | None = None,
    read_documents: DocumentReader | None = None,
) -> FastAPI:
    api = core.api if core is not None else ApiSettings()
    app = FastAPI(
        title="IT Helpdesk API",
        version=version("helpdesk"),
        lifespan=None
        if core is not None
        else _production_core_lifespan(
            api, open_chat, build_directory, build_sign_in, build_demo_reset, read_documents
        ),
        dependencies=[Depends(verify_csrf)],
        generate_unique_id_function=_operation_id,
    )
    if core is not None:
        app.state.core = core
        _serve_agent_callbacks(app, core)
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=api.cors_origins,
        allow_credentials=True,
        allow_methods=_ALLOWED_METHODS,
        allow_headers=_ALLOWED_HEADERS,
    )
    install_error_handlers(app)

    root = APIRouter(
        prefix=API_PREFIX,
        responses={status: {"model": ErrorResponse} for status in _ERROR_STATUSES},
    )
    for module in (
        auth,
        external_login,
        conversations,
        events,
        tickets,
        approvals,
        desk,
        audit,
        trace,
        demo,
        phone,
        people,
        access,
        sync,
        search,
    ):
        root.include_router(module.router)

    @root.get("/health", operation_id="health", response_model=Health, tags=["health"])
    def health(core: Core) -> Health:
        return Health(
            status="ok",
            demo_mode=core.rc.settings.demo_mode,
            external_sign_in=core.external is not None,
            demo_reset=core.reset_demo is not None,
        )

    app.include_router(root)
    install_stream_schema(app)
    serve_frontend(app, web_dist)
    return app
