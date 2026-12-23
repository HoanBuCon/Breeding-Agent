"""VD-009: whoever holds a duplicate hears how the original ticket ended."""

import pytest
from company_rows import add_conversation, build_world
from sqlalchemy import select
from ticket_rows import events_of, incident_draft, logged_in_ctx

from helpdesk.models.conversations import ConversationEvent
from helpdesk.models.enums import TicketStatus
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.desk import desk_actions, requester_view
from helpdesk.services.tickets import filing, transitions

S = TicketStatus
STAFF = ActionContext(channel="portal", role="it_agent", actor_employee_id=1, source_key="s")


@pytest.fixture
def world(owner_session):
    return build_world(owner_session, locked=False)


@pytest.fixture
def pair(owner_session, session, frozen_clock, world):
    """A parent of Bob's and a duplicate of Alice's, already linked."""
    made = []
    for index, who in enumerate((world.bob, world.alice)):
        conversation = add_conversation(owner_session, f"c-{index}")
        ticket, _ = filing.open_ticket(
            session,
            logged_in_ctx(who.id, conversation.id),
            incident_draft(subject=f"Máy in kẹt giấy {index}"),
            clock=frozen_clock,
        )
        made.append(ticket)
    parent, child = made
    desk_actions.link_duplicate(
        session,
        STAFF,
        child.number,
        parent.number,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )
    session.commit()
    return parent, child


def move(session, clock, ticket, *path):
    for status in path:
        transitions.change_status(session, STAFF, ticket, status, clock=clock)
    session.commit()


def notices(session, child):
    """Outbox rows of the duplicate's conversation after the one of the linking itself."""
    rows = session.scalars(
        select(ConversationEvent)
        .where(ConversationEvent.conversation_id == child.conversation_id)
        .order_by(ConversationEvent.id)
    ).all()
    return [row.payload for row in rows][1:]


def requester_notes(session, clock, world, child):
    ctx = ActionContext(channel="portal", actor_employee_id=world.alice.id)
    seen = requester_view.my_ticket_detail(session, ctx, child.number, clock=clock)
    linked = [e for e in seen["events"] if e["event_type"] == "linked"]
    return seen, linked


@pytest.mark.parametrize(
    ("path", "word"),
    [
        ((S.TRIAGED, S.IN_PROGRESS, S.RESOLVED), "đã được giải quyết"),
        ((S.CANCELLED,), "đã được hủy"),
    ],
)
def test_the_duplicate_requester_is_told_without_learning_anything_of_the_other(
    pair, session, frozen_clock, world, path, word
):
    parent, child = pair

    move(session, frozen_clock, parent, *path)

    (payload,) = notices(session, child)
    assert payload["ticket_number"] == child.number
    assert (payload["from_status"], payload["to_status"]) == ("cancelled", "cancelled")
    assert word in payload["note"]
    seen, linked = requester_notes(session, frozen_clock, world, child)
    (entry,) = linked
    assert entry["payload"] == {"public_note": payload["note"]}
    assert entry["actor_type"] == "system"
    assert parent.number not in str(seen) and parent.number not in str(payload)
    assert world.bob.full_name not in str(seen)
    assert child.status == "cancelled"


def test_nothing_is_told_before_the_original_ends(pair, session, frozen_clock, world):
    parent, child = pair

    move(session, frozen_clock, parent, S.TRIAGED, S.IN_PROGRESS)

    assert notices(session, child) == []
    assert requester_notes(session, frozen_clock, world, child)[1] == []


def test_each_outcome_is_told_once_however_often_the_original_cycles(
    pair, session, frozen_clock, world
):
    parent, child = pair

    move(session, frozen_clock, parent, S.TRIAGED, S.IN_PROGRESS, S.RESOLVED)
    move(session, frozen_clock, parent, S.TRIAGED, S.IN_PROGRESS, S.RESOLVED)
    move(session, frozen_clock, parent, S.CLOSED)

    assert len(notices(session, child)) == 1
    assert len(events_of(session, child, "linked")) == 2  # the link itself and one notice


def test_a_cancel_after_a_resolution_is_still_told(pair, session, frozen_clock, world):
    parent, child = pair

    move(session, frozen_clock, parent, S.TRIAGED, S.IN_PROGRESS, S.RESOLVED)
    move(session, frozen_clock, parent, S.TRIAGED, S.CANCELLED)

    assert len(notices(session, child)) == 2
