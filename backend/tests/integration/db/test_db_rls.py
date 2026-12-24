"""Row-level security on documents and document_chunks (ERD section 4, BR-19 second layer)."""

from dataclasses import dataclass

import pytest
from db_rows import acl, chunk, document
from sqlalchemy import text
from sqlalchemy.orm import Session

from helpdesk.core.config import Settings
from helpdesk.core.db import make_engine, set_rls_context

pytestmark = pytest.mark.db

PUBLIC = "DOC-PUBLIC"
INTERNAL = "DOC-INTERNAL"
HR_ONLY = "DOC-RESTRICTED-NS"
ADMIN_ONLY = "DOC-RESTRICTED-ADMIN"
NO_ACL = "DOC-RESTRICTED-NOACL"
EMPTY_ACL = "DOC-RESTRICTED-EMPTY-VALUE"
EVERYTHING = {PUBLIC, INTERNAL, HR_ONLY, ADMIN_ONLY, NO_ACL, EMPTY_ACL}


@dataclass(frozen=True)
class Who:
    authenticated: bool
    department: str | None = None
    role: str | None = None


MATRIX = {
    "anonymous": (Who(False), {PUBLIC}),
    "anonymous claiming a department and role": (Who(False, "NS", "it_admin"), {PUBLIC}),
    "internal, no department or role": (Who(True), {PUBLIC, INTERNAL}),
    "internal, unrelated department": (Who(True, "KT", "employee"), {PUBLIC, INTERNAL}),
    "department match": (Who(True, "NS", "employee"), {PUBLIC, INTERNAL, HR_ONLY}),
    "role match": (Who(True, "KT", "it_admin"), {PUBLIC, INTERNAL, ADMIN_ONLY}),
    "department and role match": (
        Who(True, "NS", "it_admin"),
        {PUBLIC, INTERNAL, HR_ONLY, ADMIN_ONLY},
    ),
    # a department code must not satisfy a principal of type role
    "department value used as role": (Who(True, "KT", "NS"), {PUBLIC, INTERNAL}),
    # ACL rows whose value is '' must not match an emptied variable
    "empty department and role": (Who(True, "", ""), {PUBLIC, INTERNAL}),
}


@pytest.fixture
def corpus(owner_session: Session) -> None:
    for code, visibility in (
        (PUBLIC, "public"),
        (INTERNAL, "internal"),
        (HR_ONLY, "restricted"),
        (ADMIN_ONLY, "restricted"),
        (NO_ACL, "restricted"),
        (EMPTY_ACL, "restricted"),
    ):
        doc = document(owner_session, code, visibility)
        chunk(owner_session, doc.id, 1, text=code)
        chunk(owner_session, doc.id, 2, text=code)
        if code == HR_ONLY:
            acl(owner_session, doc.id, "department", "NS")
        if code == ADMIN_ONLY:
            acl(owner_session, doc.id, "role", "it_admin")
        if code == EMPTY_ACL:
            acl(owner_session, doc.id, "department", "")
            acl(owner_session, doc.id, "role", "")
    owner_session.commit()


def visible_documents(session: Session) -> set[str]:
    return set(session.execute(text("SELECT code FROM documents")).scalars())


def visible_chunks(session: Session) -> set[str]:
    """Chunk text equals the code of its document; the count catches missing or extra chunks."""
    rows = session.execute(text("SELECT text FROM document_chunks")).scalars().all()
    assert len(rows) == 2 * len(set(rows))
    return set(rows)


def test_visibility_matrix(session: Session, corpus: None) -> None:
    for case, (who, expected) in MATRIX.items():
        set_rls_context(
            session, authenticated=who.authenticated, department=who.department, role=who.role
        )
        assert visible_documents(session) == expected, case
        assert visible_chunks(session) == expected, case


def test_variables_do_not_leak_between_transactions_on_a_pooled_connection(
    settings: Settings, test_database: str, corpus: None
) -> None:
    engine = make_engine(settings, role="app", database=test_database, pool_size=1, max_overflow=0)
    try:
        with engine.begin() as conn:
            pid = conn.execute(text("SELECT pg_backend_pid()")).scalar()
            set_rls_context(conn, authenticated=True, department="NS", role="it_admin")
            seen = set(conn.execute(text("SELECT code FROM documents")).scalars())
            assert seen == EVERYTHING - {NO_ACL, EMPTY_ACL}
        with engine.begin() as conn:
            # same backend process, new transaction, nothing set
            assert conn.execute(text("SELECT pg_backend_pid()")).scalar() == pid
            # once SET LOCAL has ended the setting reads '' (not NULL): the policy must cope
            current = conn.execute(text("SELECT current_setting('app.authenticated', true)"))
            assert current.scalar() == ""
            assert set(conn.execute(text("SELECT code FROM documents")).scalars()) == {PUBLIC}
            assert set(conn.execute(text("SELECT text FROM document_chunks")).scalars()) == {PUBLIC}
        with engine.connect() as conn:
            # a rolled-back transaction must not leave its variables behind either
            set_rls_context(conn, authenticated=True, department="NS", role=None)
            conn.rollback()
            assert set(conn.execute(text("SELECT code FROM documents")).scalars()) == {PUBLIC}
            conn.rollback()
    finally:
        engine.dispose()
