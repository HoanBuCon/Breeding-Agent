"""What the application role may and may not do (ERD section 4)."""

import pytest
from db_rows import (
    NOW,
    account,
    add,
    chunk,
    conversation,
    denied,
    department,
    document,
    employee,
    group,
    membership,
    ticket,
)
from sqlalchemy import Engine, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from helpdesk.models.audit import AuditLog
from helpdesk.models.conversations import LlmCall, Message
from helpdesk.models.itsm import TicketEvent
from helpdesk.models.org import Account

pytestmark = pytest.mark.db

_AUDIT = {
    "ts": NOW,
    "actor_type": "agent",
    "channel": "agent",
    "action": "account.unlock",
    "target_type": "account",
    "outcome": "success",
    "policy_mode": "enforce",
}


def _run(session: Session, statement: str) -> None:
    session.execute(text(statement))


def test_app_can_append_to_the_audit_log_but_never_change_or_remove_rows(
    session: Session, owner_session: Session
) -> None:
    add(owner_session, AuditLog(**_AUDIT))
    owner_session.commit()
    add(session, AuditLog(**{**_AUDIT, "action": "access.request"}))  # INSERT is allowed
    assert session.execute(text("SELECT count(*) FROM audit_log")).scalar() == 2

    denied(session, lambda: _run(session, "UPDATE audit_log SET outcome = 'denied'"))
    denied(session, lambda: _run(session, "DELETE FROM audit_log"))
    denied(session, lambda: _run(session, "TRUNCATE audit_log"))


def test_append_only_trace_tables_cannot_be_updated(
    session: Session, owner_session: Session
) -> None:
    dept = department(owner_session)
    emp = employee(owner_session, dept.id)
    conv = conversation(owner_session)
    tkt = ticket(owner_session, requester_id=emp.id)
    add(
        owner_session,
        TicketEvent(
            ticket_id=tkt.id, actor_type="system", event_type="created", payload={}, created_at=NOW
        ),
    )
    add(
        owner_session,
        Message(conversation_id=conv.id, seq=1, role="user", content="hi", created_at=NOW),
    )
    add(owner_session, LlmCall(conversation_id=conv.id, purpose="agent", model="m", created_at=NOW))
    owner_session.commit()
    for update, delete in (
        ("UPDATE ticket_events SET event_type = 'comment'", "DELETE FROM ticket_events"),
        ("UPDATE messages SET content = 'edited'", "DELETE FROM messages"),
        ("UPDATE llm_calls SET model = 'other'", "DELETE FROM llm_calls"),
    ):
        denied(session, lambda s=update: _run(session, s))
        denied(session, lambda s=delete: _run(session, s))


def test_app_cannot_write_documents_acl_or_chunks(session: Session, owner_session: Session) -> None:
    doc = document(owner_session, "KB-001", "restricted")
    chunk(owner_session, doc.id)
    owner_session.commit()
    statements = (
        "INSERT INTO documents (code, title, kind, visibility, version, effective_date, "
        "source_path, source_format, content_hash, ingested_at) VALUES "
        "('X', 'x', 'howto', 'public', '1', '2026-01-01', 'p', 'md', 'h', now())",
        "INSERT INTO document_acl (document_id, principal_type, principal_value) "
        "VALUES (1, 'role', 'employee')",
        "INSERT INTO document_chunks (document_id, ord, heading_path, text, text_norm) "
        "VALUES (1, 9, 'h', 't', 't')",
        "UPDATE documents SET visibility = 'public'",
        "UPDATE document_acl SET principal_value = 'x'",
        "UPDATE document_chunks SET text = 'x'",
        "DELETE FROM documents",
        "DELETE FROM document_acl",
        "DELETE FROM document_chunks",
    )
    for statement in statements:
        denied(session, lambda s=statement: _run(session, s))


def test_app_can_read_and_write_ordinary_tables_and_remove_memberships(
    session: Session, owner_session: Session
) -> None:
    dept = department(owner_session)
    emp = employee(owner_session, dept.id)
    acc = account(owner_session, emp.id)
    grp = group(owner_session)
    owner_session.commit()

    member = membership(session, grp.id, acc.id)
    ticket(session, requester_id=emp.id)
    acc_in_app = session.get(Account, acc.id)
    assert acc_in_app is not None
    acc_in_app.failed_login_count = 3
    session.flush()
    session.delete(member)
    session.flush()
    assert session.execute(text("SELECT count(*) FROM group_memberships")).scalar() == 0
    denied(session, lambda: _run(session, "DELETE FROM accounts"))


def test_roles_are_not_privileged(owner_session: Session) -> None:
    rows = owner_session.execute(
        text(
            "SELECT rolname, rolsuper, rolbypassrls, rolcreaterole, rolcreatedb "
            "FROM pg_roles WHERE rolname IN ('helpdesk_owner', 'helpdesk_app')"
        )
    ).all()

    assert {r[0]: tuple(r[1:]) for r in rows} == {
        "helpdesk_owner": (False,) * 4,
        "helpdesk_app": (False,) * 4,
    }


def test_app_cannot_create_objects_or_escape_rls(app_engine: Engine) -> None:
    for statement in (
        "CREATE TABLE public.rogue (id int)",
        "ALTER TABLE documents DISABLE ROW LEVEL SECURITY",
        "DROP TABLE audit_log",
        "SET ROLE helpdesk_owner",
    ):
        with pytest.raises(ProgrammingError), app_engine.begin() as conn:
            conn.execute(text(statement))
