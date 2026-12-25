"""The search box: each person finds only what they may open."""

import pytest
from api_support import add_ticket, file_access_request
from sqlalchemy import select

from helpdesk.models.conversations import Conversation, RequesterMessage
from helpdesk.services.text_search import excerpt


def test_tickets_and_conversations_are_found_without_vietnamese_marks(
    api, world, rc, owner_session
):
    printer = add_ticket(rc, world.alice, subject="Máy in kẹt giấy", service_code="SV-14")
    others = add_ticket(rc, world.bob, subject="Máy in hết mực", service_code="SV-14")
    alice, bob, dave = (api.browser_of(p) for p in (world.alice, world.bob, world.dave))
    chat = alice.post("/conversations").json()["public_id"]
    named = alice.post("/conversations").json()["public_id"]
    alice.post(f"/conversations/{named}/title", {"title": "Đổi máy in"})
    chat_id = owner_session.scalars(
        select(Conversation.id).where(Conversation.public_id == chat)
    ).one()
    owner_session.add_all(
        RequesterMessage(conversation_id=chat_id, content=text, created_at=rc.clock.now())
        for text in ("Chào bạn", "Máy của tôi in không ra giấy")
    )
    owner_session.commit()

    found = alice.get("/search?q=MAY in").json()

    assert [t["number"] for t in found["tickets"]] == [printer]
    by_id = {c["public_id"]: c for c in found["conversations"]}
    assert set(by_id) == {chat, named}
    assert by_id[chat]["preview"] == "Chào bạn"
    assert by_id[chat]["excerpt"] == "Máy của tôi in không ra giấy"
    assert by_id[named]["excerpt"] is None
    assert bob.get("/search?q=may in").json()["conversations"] == []
    # IT staff find every ticket, but nobody else's conversation
    staff = dave.get("/search?q=may in").json()
    assert {t["number"] for t in staff["tickets"]} == {printer, others}
    assert staff["conversations"] == []


def test_approvals_and_people_go_to_who_handles_them(api, world, rc, owner_session):
    filed = file_access_request(rc, owner_session, world)

    def found(person, kind, q):
        return api.browser_of(person).get("/search", params={"q": q}).json()[kind]

    (hit,) = found(world.owner, "approvals", filed.approval_number)
    assert hit["requester_name"] == world.alice.full_name
    for other in (world.alice, world.bob, world.carol):
        assert found(other, "approvals", filed.approval_number) == []
    # Bob heads Alice's department; Alice manages nobody
    assert [p["employee_code"] for p in found(world.bob, "people", "nv0001")] == ["NV0001"]
    assert found(world.alice, "people", "nv0001") == []


def test_a_visitor_cannot_search(api, world):
    assert api.browser().get("/search?q=may").status_code == 401


@pytest.mark.parametrize(
    ("content", "shown"),
    [
        ("Máy in kẹt", "Máy in kẹt"),
        ("a " * 40 + "MÁY IN" + " b" * 100, "…" + "a " * 15 + "MÁY IN" + " b" * 42 + "…"),
    ],
)
def test_the_excerpt_shows_the_words_that_matched(content, shown):
    assert excerpt(content, "may in") == shown
