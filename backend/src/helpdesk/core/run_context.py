"""Everything a process needs to run the system, built explicitly (no module-level singletons)."""

from dataclasses import dataclass, field

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from helpdesk.core.clock import Clock, SystemClock
from helpdesk.core.config import Settings
from helpdesk.core.db import make_engine, make_session_factory
from helpdesk.core.directory import DirectoryAdapter
from helpdesk.core.retrieval import RetrievalModels
from helpdesk.core.rng import Rng, SystemRng


@dataclass(frozen=True)
class RunContext:
    settings: Settings
    engine: Engine
    session_factory: sessionmaker[Session]
    clock: Clock
    rng: Rng
    retrieval_models: RetrievalModels = field(default_factory=RetrievalModels)
    # None: accounts and groups are this database itself, changed in the same transaction.
    directory: DirectoryAdapter | None = None

    def close(self) -> None:
        self.engine.dispose()


def build_run_context(
    settings: Settings | None = None,
    *,
    clock: Clock | None = None,
    rng: Rng | None = None,
    database: str | None = None,
    retrieval_models: RetrievalModels | None = None,
    directory: DirectoryAdapter | None = None,
) -> RunContext:
    """Application-role context. ``database`` overrides ``settings.db_name`` (evaluation runs)."""
    settings = settings or Settings()  # pyright: ignore[reportCallIssue]
    engine = make_engine(settings, role="app", database=database)
    return RunContext(
        settings=settings,
        engine=engine,
        session_factory=make_session_factory(engine),
        clock=clock or SystemClock(),
        rng=rng or SystemRng(),
        retrieval_models=retrieval_models or RetrievalModels(),
        directory=directory,
    )
