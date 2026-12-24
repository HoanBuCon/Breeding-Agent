"""CHECKs, partial unique indexes and keys of ERD section 4 reject bad rows."""

import pytest
from db_rows import (
    NOW,
    account,
    add,
    approval,
    conversation,
    department,
    employee,
    group,
    invocation,
    membership,
    rejected_by,
    ticket,
)
from sqlalchemy.orm import Session

from helpdesk.models.org import RegisteredDevice

pytestmark = pytest.mark.db


@pytest.fixture
def people(session: Session) -> tuple[int, int, int]:
    dept = department(session)
    return (
        dept.id,
        employee(session, dept.id, "NV0001").id,
        employee(session, dept.id, "NV0002").id,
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


class TestIdentityRules:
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
