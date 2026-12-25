"""Minimal valid rows for the database tests; override any column with keyword arguments."""

from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

import psycopg
import pytest
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from agent67.models.documents import Document, DocumentAcl, DocumentChunk
from helpdesk.models.access import Group, GroupMembership
from helpdesk.models.conversations import Conversation, ToolInvocation
from helpdesk.models.itsm import ApprovalRequest, Ticket
from helpdesk.models.org import Account, Department, Employee

NOW = datetime(2026, 1, 5, 8, 0, tzinfo=UTC)
LATER = datetime(2026, 1, 6, 8, 0, tzinfo=UTC)


def add[T](session: Session, row: T) -> T:
    session.add(row)
    session.flush()
    return row


def department(session: Session, code: str = "IT", **kw: Any) -> Department:
    return add(session, Department(**{"code": code, "name": f"Dept {code}", **kw}))


def employee(session: Session, department_id: int, code: str = "NV0001", **kw: Any) -> Employee:
    values: dict[str, Any] = {
        "code": code,
        "full_name": f"Employee {code}",
        "email": f"{code.lower()}@endfield.local",
        "department_id": department_id,
        "title": "Staff",
        "role": "employee",
        "employment_status": "active",
    }
    return add(session, Employee(**{**values, **kw}))


def account(session: Session, employee_id: int, username: str = "user1", **kw: Any) -> Account:
    values: dict[str, Any] = {
        "employee_id": employee_id,
        "username": username,
        "password_hash": "x",
        "status": "active",
    }
    return add(session, Account(**{**values, **kw}))


def group(session: Session, code: str = "GRP-1", **kw: Any) -> Group:
    return add(session, Group(**{"code": code, "name": code, "kind": "resource_access", **kw}))


def membership(session: Session, group_id: int, account_id: int, **kw: Any) -> GroupMembership:
    values: dict[str, Any] = {
        "group_id": group_id,
        "account_id": account_id,
        "granted_at": NOW,
        "granted_via": "seed",
    }
    return add(session, GroupMembership(**{**values, **kw}))


def conversation(session: Session, public_id: str = "c-1", **kw: Any) -> Conversation:
    values: dict[str, Any] = {
        "public_id": public_id,
        "access_token_hash": "h",
        "source_key": "s",
        "status": "active",
        "agent_config": "A1",
        "started_at": NOW,
    }
    return add(session, Conversation(**{**values, **kw}))


def ticket_values(**kw: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "number": "REQ-000001",
        "type": "service_request",
        "category": "account",
        "subcategory": "password_reset",
        "requester_verification": "session",
        "subject": "s",
        "description": "d",
        "priority": "P3",
        "status": "new",
        "assigned_group": "L1",
        "channel": "portal",
        "sla_response_due": LATER,
        "sla_resolve_due": LATER,
        "created_at": NOW,
        "updated_at": NOW,
    }
    return {**values, **kw}


def ticket(session: Session, **kw: Any) -> Ticket:
    return add(session, Ticket(**ticket_values(**kw)))


def approval_values(
    ticket_id: int, requester_id: int, approver_id: int, **kw: Any
) -> dict[str, Any]:
    values: dict[str, Any] = {
        "number": "APR-000001",
        "ticket_id": ticket_id,
        "requester_id": requester_id,
        "approver_id": approver_id,
        "action_type": "grant_access",
        "action_params": {"beneficiary_account_id": 1, "resource_code": "KT-BANGLUONG"},
        "action_hash": "hash-1",
        "justification": "needed",
        "status": "pending",
        "expires_at": LATER,
        "created_at": NOW,
    }
    return {**values, **kw}


def approval(session: Session, *ids: int, **kw: Any) -> ApprovalRequest:
    return add(session, ApprovalRequest(**approval_values(*ids, **kw)))


def invocation(session: Session, conversation_id: int, **kw: Any) -> ToolInvocation:
    values: dict[str, Any] = {
        "conversation_id": conversation_id,
        "tool_call_id": "call-1",
        "state": "started",
        "tool_name": "get_ticket",
        "arguments": {},
        "decision": "allow",
        "guard_outcome": "pass",
        "created_at": NOW,
    }
    return add(session, ToolInvocation(**{**values, **kw}))


def document(session: Session, code: str, visibility: str = "internal", **kw: Any) -> Document:
    values: dict[str, Any] = {
        "code": code,
        "title": code,
        "kind": "howto",
        "visibility": visibility,
        "version": "1.0",
        "effective_date": date(2026, 1, 1),
        "source_path": f"knowledge/{code}.md",
        "source_format": "md",
        "content_hash": "0" * 64,
        "ingested_at": NOW,
    }
    return add(session, Document(**{**values, **kw}))


def acl(session: Session, document_id: int, principal_type: str, value: str) -> DocumentAcl:
    return add(
        session,
        DocumentAcl(document_id=document_id, principal_type=principal_type, principal_value=value),
    )


def chunk(
    session: Session, document_id: int, ord_: int = 1, text: str = "t", **kw: Any
) -> DocumentChunk:
    values: dict[str, Any] = {
        "document_id": document_id,
        "ord": ord_,
        "heading_path": "h",
        "text": text,
        "text_norm": text,
    }
    return add(session, DocumentChunk(**{**values, **kw}))


def rejected_by(session: Session, constraint: str, action: Callable[[], object]) -> None:
    """Run ``action`` in a savepoint and require the database to refuse it with ``constraint``."""
    with pytest.raises(IntegrityError) as caught, session.begin_nested():
        action()
    original = caught.value.orig
    assert isinstance(original, psycopg.Error)
    assert original.diag.constraint_name == constraint


def denied(session: Session, action: Callable[[], object]) -> None:
    """Require a permission error (SQLSTATE 42501) from ``action``, run in a savepoint."""
    with pytest.raises(DBAPIError) as caught, session.begin_nested():
        action()
    assert getattr(caught.value.orig, "sqlstate", None) == "42501", caught.value
