"""Ingesting a folder as the command line does: with the codes Core knows."""

from pathlib import Path

from sqlalchemy.orm import Session

from agent67.knowledge.ingest import IngestReport, ingest_knowledge
from helpdesk.core.clock import Clock
from helpdesk.services.people.directory import reference_codes


def ingest(session: Session, directory: Path, *, clock: Clock) -> IngestReport:
    departments, employees = reference_codes(session)
    return ingest_knowledge(
        session, directory, clock=clock, department_codes=departments, employee_codes=employees
    )
