"""The approver and IT read what the requester typed, not only what the agent wrote."""

from datetime import timedelta

import pytest
from access_rows import conversation_for
from api_support import add_ticket, file_access_request
from sqlalchemy import select
from ticket_rows import incident_draft, logged_in_ctx

from helpdesk.models.conversations import Conversation
from helpdesk.models.enums import MessageRole, TicketStatus
from helpdesk.models.itsm import Ticket
from helpdesk.services.conversation import trace
from helpdesk.services.tickets import filing


@pytest.fixture
def chat(rc, world, owner_session, frozen_clock):
    """Alice's conversation; every step happens one second after the previous one."""

    class Chat:
        def __init__(self) -> None:
            self.id = conversation_for(owner_session, world.alice, "c-1").id

        def say(self, text: str, role: MessageRole = MessageRole.USER) -> None:
            frozen_clock.advance(timedelta(seconds=1))
            with rc.session_factory() as session:
                trace.add_message(session, rc.clock, self.id, role=role, content=text)
                session.commit()

        def ticket(self) -> str:
            frozen_clock.advance(timedelta(seconds=1))
            with rc.session_factory() as session:
                ctx = logged_in_ctx(world.alice.id, self.id)
                ticket, _ = filing.open_ticket(
                    session,
                    ctx,
                    # Without a service code a second ticket is not merged into the first.
                    incident_draft(service_code=None),
                    clock=rc.clock,
                    status=TicketStatus.NEW,
                )
                session.commit()
                return ticket.number

    return Chat()


def words(api, world, number: str) -> list[str]:
    response = api.browser_of(world.dave).get(f"/desk/tickets/{number}")
    return response.json()["requester_messages"]


def test_it_reads_what_the_person_typed_before_the_ticket_and_nothing_else(api, world, chat):
    chat.say("Máy in  hỏng\nem cần gấp")
    chat.say("Bạn đã thử khởi động lại chưa?", MessageRole.ASSISTANT)
    chat.say("rồi ạ")
    number = chat.ticket()
    chat.say("chuyện riêng sau đó")

    assert words(api, world, number) == ["Máy in  hỏng\nem cần gấp", "rồi ạ"]


def test_a_later_ticket_does_not_show_the_words_of_an_earlier_one(api, world, chat):
    chat.say("việc thứ nhất")
    first = chat.ticket()
    chat.say("việc thứ hai")
    second = chat.ticket()

    assert words(api, world, first) == ["việc thứ nhất"]
    assert words(api, world, second) == ["việc thứ hai"]


def test_two_tickets_opened_by_one_message_both_show_it(api, world, chat):
    chat.say("máy in hỏng và mất mạng")
    numbers = [chat.ticket(), chat.ticket()]

    assert numbers[0] != numbers[1]
    assert [words(api, world, n) for n in numbers] == [["máy in hỏng và mất mạng"]] * 2


def test_the_ticket_itself_does_not_hide_the_words_before_it(rc, chat, owner_session):
    chat.say("lời đầu")
    number = chat.ticket()
    chat.say("lời sau")

    ticket = owner_session.scalars(select(Ticket).where(Ticket.number == number)).one()
    shown = trace.requester_messages(owner_session, ticket, until=rc.clock.now())

    assert shown == ["lời đầu", "lời sau"]


def test_a_long_conversation_shows_its_latest_messages(api, world, chat):
    for index in range(trace.MAX_REQUESTER_MESSAGES + 1):
        chat.say(f"tin {index}")
    shown = words(api, world, chat.ticket())

    assert len(shown) == trace.MAX_REQUESTER_MESSAGES
    assert (shown[0], shown[-1]) == ("tin 1", f"tin {trace.MAX_REQUESTER_MESSAGES}")


def test_a_ticket_without_words_shows_none(api, world, rc, chat):
    assert words(api, world, add_ticket(rc, world.alice)) == []
    assert words(api, world, chat.ticket()) == []


def test_the_approver_reads_the_words_up_to_the_request(
    api, world, rc, owner_session, frozen_clock
):
    earlier = conversation_for(owner_session, world.bob, "c-2")
    with rc.session_factory() as session:
        trace.add_message(
            session, rc.clock, earlier.id, role=MessageRole.USER, content="của người khác"
        )
        session.commit()
    filed = file_access_request(rc, owner_session, world)
    conversation_id = owner_session.scalars(
        select(Conversation.id).where(Conversation.public_id == filed.public_id)
    ).one()

    def say(text: str) -> None:
        with rc.session_factory() as session:
            trace.add_message(
                session, rc.clock, conversation_id, role=MessageRole.USER, content=text
            )
            session.commit()

    say("Em cần xem để đối soát")  # same instant as the request
    frozen_clock.advance(timedelta(seconds=1))
    say("tin sau khi đã gửi yêu cầu")

    detail = api.browser_of(world.owner).get(f"/approvals/{filed.approval_number}").json()

    assert detail["requester_messages"] == ["Em cần xem để đối soát"]
    # The requester's own page has no need for it.
    mine = api.browser_of(world.alice).get(f"/tickets/{filed.ticket_number}").json()
    assert "requester_messages" not in mine
