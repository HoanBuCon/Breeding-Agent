"""Filling a database with the sample people, the documents and the demo activity. It joins Core
and Agent 67, so only the command line and the server import it."""

import logging
from collections.abc import Callable

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from agent67.checkpoint import setup_checkpoint_tables
from agent67.knowledge.ingest import (
    IngestReport,
    embed_chunks,
    has_knowledge_sources,
    ingest_knowledge,
    read_knowledge,
)
from agent67.knowledge.onnx_models import load_retrieval_models
from helpdesk import assembly
from helpdesk.api.schemas.demo import DemoAudienceOut, DemoDocumentOut, DemoSectionOut
from helpdesk.core import db_admin
from helpdesk.core.clock import SystemClock
from helpdesk.core.config import IdentityProvider, Settings, TicketDesk
from helpdesk.core.retrieval import RetrievalModels
from helpdesk.seed import populate
from helpdesk.seed.activity import add_activity
from helpdesk.services.people.directory import reference_codes

logger = logging.getLogger(__name__)

Say = Callable[[str], None]


def ingest_documents(
    core_engine: Engine, agent_engine: Engine, settings: Settings, models: RetrievalModels
) -> tuple[IngestReport, int | None]:
    """Make the document tables match ``KNOWLEDGE_DIR``, then embed the chunks that lack a vector
    when an embedder is loaded (None means no embedder); needs the owner role."""
    with Session(core_engine) as session:
        departments, employees = reference_codes(session)
    with Session(agent_engine) as session, session.begin():
        report = ingest_knowledge(
            session,
            settings.knowledge_dir,
            clock=SystemClock(),
            department_codes=departments,
            employee_codes=employees,
        )
        embedded = embed_chunks(session, models.embedder) if models.embedder else None
        return report, embedded


def describe_ingest(report: IngestReport, embedded: int | None) -> str:
    text = (
        f"documents: {len(report.created)} created, {len(report.updated)} updated, "
        f"{len(report.unchanged)} unchanged, {len(report.removed)} removed"
    )
    if embedded is not None:
        text += f"; {embedded} chunk(s) embedded"
    return text


def populate_hook(
    settings: Settings, database: str, *, empty: bool = False, say: Say
) -> Callable[[Engine, Engine], None]:
    """Sample data and documents (unless ``empty``) and the checkpoint tables, as the owner
    roles. ``database`` is Core's; the checkpoint tables go where Agent 67's tables are."""

    def hook(core_engine: Engine, agent_engine: Engine) -> None:
        if not empty:
            counts = populate(
                core_engine,
                clock=SystemClock(),
                secret=settings.app_secret_key.get_secret_value(),
            )
            say("seeded: " + ", ".join(f"{n} {kind}" for kind, n in counts.items()))
            if settings.knowledge_dir.is_dir() and has_knowledge_sources(settings.knowledge_dir):
                models = load_retrieval_models(settings)
                say(describe_ingest(*ingest_documents(core_engine, agent_engine, settings, models)))
        setup_checkpoint_tables(settings, settings.agent_db_name or database)

    return hook


def build_demo_database(settings: Settings, *, say: Say = logger.info) -> None:
    """Put a fresh ``helpdesk_demo`` in the place of the present one, if any. It is built under
    another name first: a failure leaves the old one as it was, and a server that uses it only
    loses its connections for a moment."""
    building = db_admin.DEMO_DATABASE_BUILDING
    settings = settings.model_copy(update={"agent_db_name": "", "db_name": building})
    base = populate_hook(settings, building, say=say)

    def fill(core_engine: Engine, agent_engine: Engine) -> None:
        base(core_engine, agent_engine)
        secret = settings.app_secret_key.get_secret_value()
        counts = add_activity(core_engine, clock=SystemClock(), secret=secret)
        say("tickets: " + ", ".join(f"{n} {status}" for status, n in counts.items()))

    assembly.reset_databases(settings, building, populate=fill)
    db_admin.replace_database(settings, building, db_admin.DEMO_DATABASE)


def demo_reset(settings: Settings) -> Callable[[], None] | None:
    """What the reset button of the portal runs. None unless this server is the one of
    ``make try``: demo mode, on ``helpdesk_demo`` and nothing outside it."""
    is_try = (
        settings.demo_mode
        and settings.db_name == db_admin.DEMO_DATABASE
        and not settings.agent_db_name
        and not settings.agent_base_url
        and settings.ticket_desk is TicketDesk.CORE
        and settings.identity_provider is IdentityProvider.SIMULATED
    )
    return (lambda: build_demo_database(settings)) if is_try else None


def read_documents(settings: Settings) -> list[DemoDocumentOut]:
    """The documents of ``KNOWLEDGE_DIR`` as they are ingested, sections numbered as cited."""
    if not settings.knowledge_dir.is_dir():
        return []
    return [
        DemoDocumentOut(
            code=document.meta.code,
            title=document.meta.title,
            kind=document.meta.kind.value,
            visibility=document.meta.visibility.value,
            audience=[
                DemoAudienceOut(type=p.principal_type.value, value=p.value)
                for p in document.meta.principals
            ],
            owner_code=document.meta.owner,
            version=document.meta.version,
            effective_date=document.meta.effective_date,
            sections=[
                DemoSectionOut(number=chunk.ord, heading=chunk.heading_path, text=chunk.text)
                for chunk in document.chunks
            ],
        )
        for document in read_knowledge(settings.knowledge_dir)
    ]
