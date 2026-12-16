"""CHECKs, partial unique indexes and keys of ERD section 4 reject bad rows."""

from typing import Any

import pytest
from db_rows import (
    LATER,
    NOW,
    account,
    acl,
    add,
    approval,
    approval_values,
    chunk,
    conversation,
    department,
    document,
    employee,
    group,
    invocation,
    membership,
    rejected_by,
    ticket,
)
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from helpdesk.models.conversations import Message, ToolInvocation
from helpdesk.models.documents import DocumentChunk
from helpdesk.models.itsm import ApprovalRequest
from helpdesk.models.org import Department, OtpChallenge, RegisteredDevice

pytestmark = pytest.mark.db


@pytest.fixture
def people(session: Session) -> tuple[int, int, int]:
    dept = department(session)
    return (
        dept.id,
        employee(session, dept.id, "NV0001").id,
        employee(session, dept.id, "NV0002").id,
    )


class TestEnumChecks:
    @pytest.mark.parametrize(
        ("column", "value", "constraint"),
        [
            (
                "status",
                "escalated",
                "ck_tickets_status_valid",
            ),  # removed from the lifecycle in v0.5
            ("priority", "P5", "ck_tickets_priority_valid"),
            ("channel", "email", "ck_tickets_channel_valid"),
            ("assigned_group", "L3", "ck_tickets_assigned_group_valid"),
            ("requester_verification", "trusted", "ck_tickets_requester_verification_valid"),
        ],
    )
    def test_ticket_enums(self, session: Session, column: str, value: str, constraint: str) -> None:
        extra: dict[str, Any] = {column: value}
        if column == "status":
            extra["sla_paused_since"] = None
        rejected_by(session, constraint, lambda: ticket(session, **extra))

    def test_employee_role_and_status(self, session: Session) -> None:
        dept = department(session)
        rejected_by(
            session,
            "ck_employees_role_valid",
            lambda: employee(session, dept.id, "NV9", role="superadmin"),
        )
        rejected_by(
            session,
            "ck_employees_employment_status_valid",
            lambda: employee(session, dept.id, "NV8", employment_status="fired"),
        )

    def test_nullable_enum_accepts_null_but_not_other_values(
        self, session: Session, people: tuple[int, int, int]
    ) -> None:
        _, emp, _ = people
        account(session, emp, "ok", lock_reason=None)
        emp2 = employee(session, people[0], "NV0003").id
        rejected_by(
            session,
            "ck_accounts_lock_reason_valid",
            lambda: account(session, emp2, "bad", lock_reason="because"),
        )

    def test_audit_policy_mode(self, session: Session) -> None:
        from helpdesk.models.audit import AuditLog

        row = {
            "ts": NOW,
            "actor_type": "agent",
            "channel": "agent",
            "action": "account.unlock",
            "target_type": "account",
            "outcome": "success",
            "policy_mode": "enforce",
        }
        add(session, AuditLog(**row))
        rejected_by(
            session,
            "ck_audit_log_policy_mode_valid",
            lambda: add(session, AuditLog(**{**row, "policy_mode": "lenient"})),
        )


class TestTicketRules:
    def test_incident_needs_impact_and_urgency(self, session: Session) -> None:
        name = "ck_tickets_incident_needs_impact_urgency"
        incident = {"number": "INC-000001", "type": "incident"}
        rejected_by(session, name, lambda: ticket(session, **incident))
        rejected_by(session, name, lambda: ticket(session, **incident, impact="org"))
        ticket(session, **incident, impact="org", urgency="high")
        ticket(session, number="REQ-000002")  # other types may leave both empty

    def test_sla_pause_exactly_while_waiting(self, session: Session) -> None:
        name = "ck_tickets_sla_paused_matches_status"
        rejected_by(session, name, lambda: ticket(session, number="A", status="pending_user"))
        rejected_by(session, name, lambda: ticket(session, number="B", sla_paused_since=NOW))
        ticket(session, number="C", status="pending_user", sla_paused_since=NOW)
        ticket(session, number="D", status="pending_approval", sla_paused_since=NOW)

    def test_one_open_intake_ticket_per_conversation_and_key(self, session: Session) -> None:
        conv = conversation(session).id
        keyed = {"intake_key": "SV-01", "conversation_id": conv}
        first = ticket(session, number="REQ-1", **keyed)
        name = "uq_tickets_open_intake_key"
        rejected_by(session, name, lambda: ticket(session, number="REQ-2", **keyed))
        # other key and other conversation are not the same action
        ticket(session, number="REQ-3", **{**keyed, "intake_key": "SV-02"})
        ticket(
            session,
            number="REQ-5",
            **{**keyed, "conversation_id": conversation(session, "c-2").id},
        )
        # tickets that own a request carry no key, so the same service may repeat
        for number in ("REQ-7", "REQ-8"):
            ticket(session, number=number, service_code="SV-01", conversation_id=conv)
        # once the first one has ended a new one may be opened
        first.status = "resolved"
        session.flush()
        ticket(session, number="REQ-6", **keyed)

    def test_ticket_number_is_unique(self, session: Session) -> None:
        ticket(session, number="REQ-1")
        rejected_by(session, "uq_tickets_number", lambda: ticket(session, number="REQ-1"))

    def test_parent_ticket_link(self, session: Session) -> None:
        parent = ticket(session, number="INC-1", type="incident", impact="org", urgency="high")
        child = ticket(session, number="INC-2", parent_ticket_id=parent.id)
        assert child.parent_ticket_id == parent.id


class TestApprovalRules:
    def test_requester_cannot_approve_own_request(
        self, session: Session, people: tuple[int, int, int]
    ) -> None:
        _, a, b = people
        t = ticket(session).id
        rejected_by(
            session,
            "ck_approval_requests_requester_not_approver",
            lambda: approval(session, t, a, a),
        )
        approval(session, t, a, b)

    def test_live_duplicate_action_is_refused_but_finished_ones_do_not_block(
        self, session: Session, people: tuple[int, int, int]
    ) -> None:
        _, a, b = people
        t = ticket(session).id
        first = approval(session, t, a, b, number="APR-1")
        name = "uq_approval_requests_live_action_hash"
        rejected_by(session, name, lambda: approval(session, t, a, b, number="APR-2"))
        first.status = "approved"
        session.flush()
        rejected_by(session, name, lambda: approval(session, t, a, b, number="APR-3"))
        first.status = "executed"
        session.flush()
        approval(session, t, a, b, number="APR-4")

    def test_approval_status_enum(self, session: Session, people: tuple[int, int, int]) -> None:
        _, a, b = people
        t = ticket(session).id
        values = approval_values(t, a, b, status="maybe")
        rejected_by(
            session,
            "ck_approval_requests_status_valid",
            lambda: add(session, ApprovalRequest(**values)),
        )


class TestIdentityRules:
    def test_one_account_per_employee(self, session: Session, people: tuple[int, int, int]) -> None:
        _, emp, _ = people
        account(session, emp, "u1")
        rejected_by(session, "uq_accounts_employee_id", lambda: account(session, emp, "u2"))

    def test_at_most_one_active_device_per_employee(
        self, session: Session, people: tuple[int, int, int]
    ) -> None:
        _, emp, other = people

        def device(employee_id: int, active: bool) -> RegisteredDevice:
            return add(
                session,
                RegisteredDevice(
                    employee_id=employee_id,
                    kind="phone",
                    address="0900000000",
                    is_active=active,
                    registered_at=NOW,
                ),
            )

        device(emp, True)
        device(emp, False)
        device(emp, False)  # any number of inactive ones
        device(other, True)
        rejected_by(session, "uq_registered_devices_active_employee", lambda: device(emp, True))

    def test_decoy_otp_challenge_has_no_employee(self, session: Session) -> None:
        conv = conversation(session).id
        challenge = add(
            session,
            OtpChallenge(
                employee_id=None,
                conversation_id=conv,
                code_hash="h",
                source_key="s",
                expires_at=LATER,
                created_at=NOW,
            ),
        )
        assert challenge.employee_id is None
        assert (challenge.status, challenge.attempts, challenge.initiated_by_owner) == (
            "pending",
            0,
            False,
        )

    def test_membership_is_unique_per_group_and_account(
        self, session: Session, people: tuple[int, int, int]
    ) -> None:
        acc = account(session, people[1]).id
        grp = group(session).id
        membership(session, grp, acc)
        rejected_by(
            session,
            "uq_group_memberships_group_account",
            lambda: membership(session, grp, acc),
        )

    def test_department_head_and_employee_department_reference_each_other(
        self, session: Session
    ) -> None:
        dept = department(session, "KT")
        head = employee(session, dept.id, "NV0001")
        dept.head_employee_id = head.id
        session.flush()
        refreshed = session.get(Department, dept.id, populate_existing=True)
        assert refreshed is not None and refreshed.head_employee_id == head.id

    def test_foreign_keys_are_enforced(self, session: Session) -> None:
        rejected_by(
            session,
            "fk_employees_department_id_departments",
            lambda: employee(session, 999_999),
        )


class TestTraceRules:
    def test_tool_call_id_is_unique_per_conversation(self, session: Session) -> None:
        one, two = conversation(session, "c-1").id, conversation(session, "c-2").id
        invocation(session, one, tool_call_id="call-1")
        invocation(session, two, tool_call_id="call-1")  # another conversation: fine
        rejected_by(
            session,
            "uq_tool_invocations_conversation_call",
            lambda: invocation(session, one, tool_call_id="call-1"),
        )

    def test_natural_key_is_unique_only_when_present(self, session: Session) -> None:
        conv = conversation(session).id
        invocation(session, conv, tool_call_id="a")
        invocation(session, conv, tool_call_id="b")  # both without a natural key
        invocation(session, conv, tool_call_id="c", natural_key="reset_password:1:2")
        rejected_by(
            session,
            "uq_tool_invocations_natural_key",
            lambda: invocation(session, conv, tool_call_id="d", natural_key="reset_password:1:2"),
        )

    def test_state_and_decision_enums(self, session: Session) -> None:
        conv = conversation(session).id
        rejected_by(
            session,
            "ck_tool_invocations_state_valid",
            lambda: invocation(session, conv, state="running"),
        )
        rejected_by(
            session,
            "ck_tool_invocations_decision_valid",
            lambda: invocation(session, conv, tool_call_id="x", decision="maybe"),
        )

    def test_invocation_defaults_and_json_roundtrip(self, session: Session) -> None:
        conv = conversation(session).id
        row = invocation(session, conv, arguments={"ticket": "INC-1", "n": [1, 2]})
        session.expire(row)
        assert row.arguments == {"ticket": "INC-1", "n": [1, 2]}
        assert row.rule_ids == [] and row.shadow_violations == [] and row.result is None
        assert isinstance(session.get(ToolInvocation, row.id), ToolInvocation)


class TestDocumentRules:
    """Documents are written by the owner role only (ingestion), so these use it."""

    def test_chunk_ord_is_unique_per_document(self, owner_session: Session) -> None:
        doc = document(owner_session, "KB-001").id
        chunk(owner_session, doc, 1)
        chunk(owner_session, document(owner_session, "KB-002").id, 1)
        rejected_by(
            owner_session, "uq_document_chunks_document_ord", lambda: chunk(owner_session, doc, 1)
        )

    def test_acl_entry_is_unique(self, owner_session: Session) -> None:
        doc = document(owner_session, "HD-001", "restricted").id
        acl(owner_session, doc, "department", "NS")
        acl(owner_session, doc, "role", "NS")
        rejected_by(
            owner_session,
            "uq_document_acl_document_principal",
            lambda: acl(owner_session, doc, "department", "NS"),
        )

    def test_visibility_enum(self, owner_session: Session) -> None:
        rejected_by(
            owner_session,
            "ck_documents_visibility_valid",
            lambda: document(owner_session, "X", "secret"),
        )

    def test_embeddings_of_any_dimension_roundtrip(self, owner_session: Session) -> None:
        doc = document(owner_session, "KB-009").id
        three = chunk(owner_session, doc, 1, embedding=[0.25, 0.5, 0.75], embedding_model="m3")
        five = chunk(
            owner_session, doc, 2, embedding=[1.0, 0.0, 0.0, 0.0, 0.5], embedding_model="m5"
        )
        none = chunk(owner_session, doc, 3)
        owner_session.expire_all()
        loaded = {c.ord: c for c in owner_session.query(DocumentChunk).all()}
        assert [round(float(x), 2) for x in loaded[three.ord].embedding or []] == [0.25, 0.5, 0.75]
        assert len(loaded[five.ord].embedding or []) == 5
        assert loaded[none.ord].embedding is None

    def test_cosine_distance_query_uses_the_stored_vector(self, owner_session: Session) -> None:
        doc = document(owner_session, "KB-010").id
        chunk(owner_session, doc, 1, text="near", embedding=[1.0, 0.0, 0.0])
        chunk(owner_session, doc, 2, text="far", embedding=[0.0, 1.0, 0.0])
        best = owner_session.execute(
            text(
                "SELECT text FROM document_chunks WHERE embedding IS NOT NULL "
                "ORDER BY embedding <=> CAST(:q AS vector) LIMIT 1"
            ),
            {"q": "[0.9,0.1,0.0]"},
        ).scalar()
        assert best == "near"


class TestIdentityColumns:
    def test_ids_cannot_be_chosen_by_the_client(self, session: Session) -> None:
        with pytest.raises(DBAPIError) as caught, session.begin_nested():
            session.execute(text("INSERT INTO departments (id, code, name) VALUES (7, 'X', 'X')"))
        assert getattr(caught.value.orig, "sqlstate", None) == "428C9"

    def test_defaults_do_not_depend_on_the_database_clock(self, session: Session) -> None:
        # Times must come from the injected Clock; there is no now() default to fall back on.
        with pytest.raises(DBAPIError) as caught, session.begin_nested():
            session.execute(
                text(
                    "INSERT INTO ticket_events (ticket_id, actor_type, event_type) "
                    "VALUES (1, 'agent', 'created')"
                )
            )
        assert getattr(caught.value.orig, "sqlstate", None) == "23502"  # not_null_violation


def test_message_sequence_is_unique_per_conversation(session: Session) -> None:
    conv = conversation(session)

    def message() -> Message:
        row = Message(conversation_id=conv.id, seq=1, role="user", content="x", created_at=NOW)
        return add(session, row)

    message()
    rejected_by(session, "uq_messages_conversation_seq", message)


def test_invocation_needs_a_decision_once_done(session: Session) -> None:
    conv = conversation(session)
    undecided = {"decision": None, "guard_outcome": None}
    invocation(session, conv.id, **undecided)
    rejected_by(
        session,
        "ck_tool_invocations_done_has_decision",
        lambda: invocation(session, conv.id, tool_call_id="call-2", state="done", **undecided),
    )
