"""BR-19 for every persona, in the application layer and in RLS (ERD invariants 8 and 12)."""

from pathlib import Path

import pytest
from knowledge_corpus import add_departments, write_doc
from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.core.clock import FrozenClock
from helpdesk.core.db import set_rls_context
from helpdesk.models.documents import Document
from helpdesk.policy.context import ActionContext, IdentityLevel
from helpdesk.services.knowledge.acl import allowed_document_ids
from helpdesk.services.knowledge.ingest import ingest_knowledge

pytestmark = pytest.mark.db

PUBLIC = "KB-001"
INTERNAL = "KB-002"
NS_ONLY = "CS-001"
KT_ONLY = "CS-002"
ADMIN_ONLY = "HD-001"
HR_ROLE = "HD-002"
NS_OR_EXECUTIVE = "CS-003"
NO_ACL = "CS-004"
EVERYTHING = {PUBLIC, INTERNAL, NS_ONLY, KT_ONLY, ADMIN_ONLY, HR_ROLE, NS_OR_EXECUTIVE, NO_ACL}


def persona(
    level: IdentityLevel,
    department: str | None = None,
    role: str | None = None,
    *,
    claimed_employee_id: int | None = None,
) -> ActionContext:
    return ActionContext(
        channel="agent",
        conversation_id=1,
        identity_level=level,
        department_code=department,
        role=role,
        authenticated_employee_id=1 if level == "authenticated" else None,
        verified_employee_id=1 if level == "verified" else None,
        claimed_employee_id=claimed_employee_id,
    )


PERSONAS = {
    "anonymous": (persona("anonymous"), {PUBLIC}),
    "anonymous claiming an HR identity": (
        persona("anonymous", "NS", "it_admin", claimed_employee_id=1),
        {PUBLIC},
    ),
    "verified by OTP only (HR)": (persona("verified", "NS", "hr"), {PUBLIC}),
    "verified by OTP only (admin)": (persona("verified", "IT", "it_admin"), {PUBLIC}),
    "logged in without department or role": (persona("authenticated"), {PUBLIC, INTERNAL}),
    "accounting employee": (
        persona("authenticated", "KT", "employee"),
        {PUBLIC, INTERNAL, KT_ONLY},
    ),
    "accounting department head": (
        persona("authenticated", "KT", "dept_head"),
        {PUBLIC, INTERNAL, KT_ONLY},
    ),
    "HR staff": (
        persona("authenticated", "NS", "hr"),
        {PUBLIC, INTERNAL, NS_ONLY, HR_ROLE, NS_OR_EXECUTIVE},
    ),
    "executive": (
        persona("authenticated", "BGD", "executive"),
        {PUBLIC, INTERNAL, NS_OR_EXECUTIVE},
    ),
    "IT agent": (persona("authenticated", "IT", "it_agent"), {PUBLIC, INTERNAL}),
    "IT admin": (persona("authenticated", "IT", "it_admin"), {PUBLIC, INTERNAL, ADMIN_ONLY}),
    "a department code used as role": (
        persona("authenticated", "KT", "NS"),
        {PUBLIC, INTERNAL, KT_ONLY},
    ),
}


@pytest.fixture
def corpus(owner_session: Session, tmp_path: Path, frozen_clock: FrozenClock) -> dict[int, str]:
    add_departments(owner_session)
    for code, visibility, audience in (
        (PUBLIC, "public", None),
        (INTERNAL, "internal", None),
        (NS_ONLY, "restricted", "[{department: NS}]"),
        (KT_ONLY, "restricted", "[{department: KT}]"),
        (ADMIN_ONLY, "restricted", "[{role: it_admin}]"),
        (HR_ROLE, "restricted", "[{role: hr}]"),
        (NS_OR_EXECUTIVE, "restricted", "[{department: NS}, {role: executive}]"),
    ):
        write_doc(tmp_path, code, visibility=visibility, audience=audience)
    write_doc(tmp_path, NO_ACL, visibility="internal")
    ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)
    # Fail-closed case: a restricted document whose ACL rows are gone (rows written by hand).
    no_acl = owner_session.scalars(select(Document).where(Document.code == NO_ACL)).one()
    no_acl.visibility = "restricted"
    owner_session.commit()
    return {row.id: row.code for row in owner_session.scalars(select(Document))}


@pytest.mark.parametrize(("ctx", "expected"), PERSONAS.values(), ids=PERSONAS.keys())
def test_application_layer_and_rls_give_the_same_documents(
    owner_session: Session, session: Session, corpus: dict[int, str], ctx, expected: set[str]
) -> None:
    by_application = {corpus[i] for i in allowed_document_ids(owner_session, ctx)}
    set_rls_context(
        session,
        authenticated=ctx.identity_level == "authenticated",
        department=ctx.department_code,
        role=ctx.role,
    )
    by_rls = set(session.scalars(select(Document.code)))

    assert by_application == expected
    assert by_rls == expected


@pytest.mark.parametrize(("ctx", "expected"), PERSONAS.values(), ids=PERSONAS.keys())
def test_the_application_role_gets_the_same_result_through_its_own_rls_context(
    session: Session, corpus: dict[int, str], ctx, expected: set[str]
) -> None:
    assert {corpus[i] for i in allowed_document_ids(session, ctx)} == expected


def test_a_restricted_document_without_acl_is_visible_to_nobody(
    owner_session: Session, corpus: dict[int, str]
) -> None:
    for ctx, _ in PERSONAS.values():
        assert NO_ACL not in {corpus[i] for i in allowed_document_ids(owner_session, ctx)}


def test_every_document_exists_for_the_owner_role(corpus: dict[int, str]) -> None:
    assert set(corpus.values()) == EVERYTHING
