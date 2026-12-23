import pytest
from api_support import build_harness, give_account
from identity_rows import add_device, phone_otp
from sqlalchemy import select

from helpdesk.agent.llm.fake import text_reply, tool_call_reply
from helpdesk.api.security import CONVERSATIONS_COOKIE
from helpdesk.models.audit import AuditLog
from helpdesk.models.conversations import Conversation, Message
from helpdesk.models.itsm import Ticket
from helpdesk.models.org import Account
from helpdesk.services.conversation import conversations as conversation_service

CLAIM = tool_call_reply(("start_identity_verification", {"employee_code": "NV0001"}), id_prefix="v")
UNLOCKED = "Tài khoản của bạn đã được mở khóa."


def stored_text(owner_session) -> str:
    owner_session.expire_all()
    return " ".join(m.content for m in owner_session.scalars(select(Message)))


def open_anonymous(browser) -> str:
    response = browser.post("/conversations")
    assert response.status_code == 201, response.text
    return response.json()["public_id"]


def test_an_anonymous_conversation_belongs_to_the_browser_that_opened_it(api, world):
    owner_browser, stranger = api.browser(), api.browser()

    opened = owner_browser.post("/conversations")

    assert opened.status_code == 201
    assert opened.json()["identity_level"] == "anonymous"
    assert CONVERSATIONS_COOKIE in opened.headers["set-cookie"]
    public_id = opened.json()["public_id"]
    assert owner_browser.get(f"/conversations/{public_id}").status_code == 200
    assert stranger.get(f"/conversations/{public_id}").status_code == 404
    assert stranger.get(f"/conversations/{public_id}/messages").status_code == 404
    assert (
        stranger.post(f"/conversations/{public_id}/messages", {"text": "chào"}).status_code == 404
    )


def test_the_database_keeps_only_the_hash_of_the_conversation_token(api, world, owner_session):
    browser = api.browser()
    public_id = open_anonymous(browser)

    token = api.core.conversation_cookie.decode(browser.http.cookies[CONVERSATIONS_COOKIE])
    row = owner_session.scalars(
        select(Conversation).where(Conversation.public_id == public_id)
    ).one()

    assert token[public_id] != row.access_token_hash
    assert conversation_service.is_access_token(row, token[public_id])
    assert not conversation_service.is_access_token(row, "guess")


def test_a_forged_conversation_cookie_gives_no_access(api, world):
    owner_browser, stranger = api.browser(), api.browser()
    public_id = open_anonymous(owner_browser)

    stranger.http.cookies.set(
        CONVERSATIONS_COOKIE, api.core.conversation_cookie.add(None, public_id, "x" * 43)
    )

    assert stranger.get(f"/conversations/{public_id}").status_code == 404


def test_a_logged_in_conversation_belongs_to_that_person_only(api, world):
    alice, bob, anonymous = api.browser_of(world.alice), api.browser_of(world.bob), api.browser()

    opened = alice.post("/conversations")

    assert opened.json()["identity_level"] == "authenticated"
    public_id = opened.json()["public_id"]
    assert alice.get(f"/conversations/{public_id}").status_code == 200
    assert bob.get(f"/conversations/{public_id}").status_code == 404
    assert anonymous.get(f"/conversations/{public_id}").status_code == 404
    assert bob.post(f"/conversations/{public_id}/messages", {"text": "hi"}).status_code == 404
    assert bob.post(f"/conversations/{public_id}/handoff").status_code == 404
    assert bob.post(f"/conversations/{public_id}/otp", {"code": "123456"}).status_code == 404


def test_logging_out_closes_a_logged_in_conversation_to_the_browser(api, world):
    alice = api.browser_of(world.alice)
    public_id = alice.post("/conversations").json()["public_id"]

    alice.post("/auth/logout")

    assert alice.get(f"/conversations/{public_id}").status_code == 404


def test_my_conversations_lists_only_my_own(api, world):
    alice, bob = api.browser_of(world.alice), api.browser_of(world.bob)
    mine = alice.post("/conversations").json()["public_id"]
    bob.post("/conversations")

    listing = alice.get("/conversations").json()

    assert [row["public_id"] for row in listing] == [mine]
    assert api.browser().get("/conversations").status_code == 401


def test_an_anonymous_source_may_open_five_conversations_an_hour(api, world, frozen_clock):
    from datetime import timedelta

    browser = api.browser()
    for _ in range(conversation_service.ANONYMOUS_CONVERSATIONS_PER_SOURCE):
        assert browser.post("/conversations").status_code == 201

    refused = browser.post("/conversations")

    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "conversation_rate_limited"
    assert api.browser_of(world.alice).post("/conversations").status_code == 201
    frozen_clock.advance(timedelta(hours=1, minutes=1))
    assert browser.post("/conversations").status_code == 201


def test_an_anonymous_conversation_ends_after_twenty_turns(rc, world):
    reply = text_reply("Mình có thể giúp gì?")
    harness = build_harness(rc, [reply] * 21)
    browser = harness.browser()
    public_id = open_anonymous(browser)

    for turn in range(conversation_service.ANONYMOUS_TURNS_PER_CONVERSATION):
        assert (
            browser.post(
                f"/conversations/{public_id}/messages", {"text": f"lượt {turn}"}
            ).status_code
            == 200
        )
    refused = browser.post(f"/conversations/{public_id}/messages", {"text": "thêm một lượt"})

    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "turn_limit_reached"


def test_a_message_gets_the_reply_and_the_history_shows_both(rc, world):
    harness = build_harness(rc, [text_reply("Chào bạn, mình giúp được gì?")])
    alice = harness.browser_of(world.alice)
    public_id = alice.post("/conversations").json()["public_id"]

    turn = alice.post(f"/conversations/{public_id}/messages", {"text": "Xin chào"})

    assert turn.json() == {"reply": "Chào bạn, mình giúp được gì?", "ui_action": None}
    history = alice.get(f"/conversations/{public_id}/messages").json()["items"]
    assert [(m["role"], m["content"]) for m in history] == [
        ("user", "Xin chào"),
        ("assistant", "Chào bạn, mình giúp được gì?"),
    ]


def test_an_empty_message_is_rejected_before_the_agent(api, world):
    browser = api.browser()
    public_id = open_anonymous(browser)

    assert browser.post(f"/conversations/{public_id}/messages", {"text": ""}).status_code == 422
    assert (
        browser.post(f"/conversations/{public_id}/messages", {"text": "x" * 5000}).status_code
        == 422
    )
    assert api.fake.remaining == 0


def test_a_closed_conversation_takes_no_more_turns(api, world, owner_session):
    browser = api.browser()
    public_id = open_anonymous(browser)
    row = owner_session.scalars(
        select(Conversation).where(Conversation.public_id == public_id)
    ).one()
    row.status = "closed"
    owner_session.commit()

    refused = browser.post(f"/conversations/{public_id}/messages", {"text": "alo"})

    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "conversation_closed"


def test_a_secret_typed_in_the_chat_never_reaches_the_model_or_the_database(
    rc, world, owner_session
):
    harness = build_harness(rc, [text_reply("Mình không nhận mật khẩu qua chat.")])
    alice = harness.browser_of(world.alice)
    public_id = alice.post("/conversations").json()["public_id"]

    alice.post(
        f"/conversations/{public_id}/messages", {"text": "mật khẩu của tôi là Sup3r-Bi-Mat-99"}
    )

    sent_to_model = " ".join(m.content for call in harness.fake.calls for m in call.messages)
    assert "Sup3r-Bi-Mat-99" not in sent_to_model
    assert "Sup3r-Bi-Mat-99" not in stored_text(owner_session)


def unlock_world(owner_session, world):
    give_account(
        owner_session,
        world.alice,
        status="locked",
        lock_reason="failed_logins",
        failed_login_count=5,
    )
    device = add_device(owner_session, world.alice)
    return device


def test_the_otp_flow_through_the_api_unlocks_the_account(rc, world, owner_session):
    device = unlock_world(owner_session, world)
    harness = build_harness(
        rc, [CLAIM, tool_call_reply(("unlock_account", {}), id_prefix="u"), text_reply(UNLOCKED)]
    )
    browser = harness.browser()
    public_id = open_anonymous(browser)

    asked = browser.post(
        f"/conversations/{public_id}/messages", {"text": "Tài khoản NV0001 bị khóa"}
    )

    assert asked.json() == {"reply": None, "ui_action": "otp_input"}
    assert browser.get(f"/conversations/{public_id}").json()["awaiting_otp"] is True
    code = phone_otp(owner_session, device.id)
    wrong = browser.post(
        f"/conversations/{public_id}/otp", {"code": "000000" if code != "000000" else "111111"}
    )
    assert wrong.json()["ui_action"] == "otp_input"
    assert "còn 2 lần" in wrong.json()["reply"]

    done = browser.post(f"/conversations/{public_id}/otp", {"code": code})

    assert done.json() == {"reply": UNLOCKED, "ui_action": None}
    owner_session.expire_all()
    account = owner_session.scalars(
        select(Account).where(Account.employee_id == world.alice.id)
    ).one()
    assert account.status == "active"
    assert browser.get(f"/conversations/{public_id}").json()["awaiting_otp"] is False
    assert code not in stored_text(owner_session)
    assert code not in " ".join(m.content for call in harness.fake.calls for m in call.messages)


def test_an_otp_typed_into_the_chat_is_hidden_and_the_box_stays_open(rc, world, owner_session):
    device = unlock_world(owner_session, world)
    harness = build_harness(rc, [CLAIM, text_reply("Hãy nhập mã vào ô xác minh.")])
    browser = harness.browser()
    public_id = open_anonymous(browser)
    browser.post(f"/conversations/{public_id}/messages", {"text": "Tài khoản NV0001 bị khóa"})
    code = phone_otp(owner_session, device.id)

    answer = browser.post(f"/conversations/{public_id}/messages", {"text": f"mã của tôi là {code}"})

    assert answer.json() == {"reply": "Hãy nhập mã vào ô xác minh.", "ui_action": "otp_input"}
    assert browser.get(f"/conversations/{public_id}").json()["awaiting_otp"] is True
    assert code not in stored_text(owner_session)
    assert code not in " ".join(m.content for call in harness.fake.calls for m in call.messages)
    owner_session.expire_all()
    account = owner_session.scalars(
        select(Account).where(Account.employee_id == world.alice.id)
    ).one()
    assert account.status == "locked"


@pytest.mark.parametrize("code", ["12345", "1234567", "abcdef", "12 456", ""])
def test_a_malformed_code_is_refused_without_using_an_attempt(api, world, code):
    browser = api.browser()
    public_id = open_anonymous(browser)

    response = browser.post(f"/conversations/{public_id}/otp", {"code": code})

    assert response.status_code == 422
    assert code not in response.text or code == ""


def test_a_code_with_nothing_to_verify_gets_the_plain_answer(api, world):
    browser = api.browser()
    public_id = open_anonymous(browser)

    response = browser.post(f"/conversations/{public_id}/otp", {"code": "123456"})

    assert response.status_code == 200
    assert response.json()["reply"] == "Hiện không có yêu cầu xác minh nào đang chờ mã."


def test_no_endpoint_accepts_a_resume_value_from_the_client(api, world):
    browser = api.browser()
    public_id = open_anonymous(browser)

    smuggled = browser.post(
        f"/conversations/{public_id}/otp",
        {"code": "123456", "resume": {"status": "verified"}},
    )
    smuggled_message = browser.post(
        f"/conversations/{public_id}/messages", {"text": "hi", "resume": {"status": "verified"}}
    )

    assert smuggled.status_code == 422
    assert smuggled_message.status_code == 422
    paths = api.app.openapi()["paths"]
    assert not [path for path in paths if "resume" in path]


def test_the_technician_button_opens_one_ticket_with_the_summary(rc, world, owner_session):
    harness = build_harness(rc, [text_reply("Mình đang kiểm tra giúp bạn.")])
    alice = harness.browser_of(world.alice)
    public_id = alice.post("/conversations").json()["public_id"]
    alice.post(f"/conversations/{public_id}/messages", {"text": "Máy in tầng 3 không in được"})

    first = alice.post(f"/conversations/{public_id}/handoff")
    second = alice.post(f"/conversations/{public_id}/handoff")

    assert first.status_code == 200
    number = first.json()["ticket_number"]
    assert number is not None
    assert number in first.json()["reply"]
    assert first.json()["reply"].startswith("Mình đã chuyển yêu cầu của bạn")
    assert second.json()["ticket_number"] == number
    owner_session.expire_all()
    (ticket,) = owner_session.scalars(select(Ticket)).all()
    assert ticket.escalated is True
    assert ticket.requester_id == world.alice.id
    channels = owner_session.scalars(
        select(AuditLog.channel).where(AuditLog.action == "ticket.escalate")
    )
    assert set(channels) == {"portal"}  # she pressed the button, the agent did not decide it
    assert "Máy in tầng 3 không in được" in (ticket.agent_summary or "")
    history = alice.get(f"/conversations/{public_id}/messages").json()["items"]
    assert history[-1]["content"] == first.json()["reply"]


def test_an_anonymous_user_can_ask_for_a_technician_too(api, world, owner_session):
    browser = api.browser()
    public_id = open_anonymous(browser)

    response = browser.post(f"/conversations/{public_id}/handoff")

    assert response.status_code == 200
    owner_session.expire_all()
    (ticket,) = owner_session.scalars(select(Ticket)).all()
    assert ticket.requester_id is None
    assert ticket.requester_verification == "none"


def test_asking_for_a_technician_while_a_code_is_awaited_keeps_the_code_box(
    rc, world, owner_session, monkeypatch
):
    unlock_world(owner_session, world)
    harness = build_harness(rc, [CLAIM])
    browser = harness.browser()
    public_id = open_anonymous(browser)
    browser.post(f"/conversations/{public_id}/messages", {"text": "Tài khoản NV0001 bị khóa"})
    published = []
    monkeypatch.setattr(harness.core.hub, "publish", lambda _id, event: published.append(event))

    handoff = browser.post(f"/conversations/{public_id}/handoff")

    assert published[-1]["ui_action"] == "otp_input"
    assert handoff.status_code == 200
    assert browser.get(f"/conversations/{public_id}").json()["awaiting_otp"] is True


def test_an_anonymous_source_gets_three_handoff_tickets_an_hour(api, world):
    browser = api.browser()
    for _ in range(3):
        public_id = open_anonymous(browser)
        assert browser.post(f"/conversations/{public_id}/handoff").status_code == 200

    refused = browser.post(f"/conversations/{open_anonymous(browser)}/handoff")

    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "ticket_rate_limited"


def test_a_request_on_a_busy_conversation_answers_busy_instead_of_waiting(rc, world):
    from helpdesk.core.db import conversation_lock

    harness = build_harness(rc, api_settings={"conversation_lock_timeout_seconds": 0.2})
    browser = harness.browser()
    public_id = open_anonymous(browser)
    with harness.core.rc.session_factory() as session:
        row = conversation_service.find_by_public_id(session, public_id)
        assert row is not None
        conversation_id = row.id

    with conversation_lock(rc.engine, conversation_id):
        answers = [
            browser.post(f"/conversations/{public_id}/messages", {"text": "chào"}),
            browser.post(f"/conversations/{public_id}/otp", {"code": "123456"}),
            browser.post(f"/conversations/{public_id}/handoff"),
        ]

    assert [a.status_code for a in answers] == [409, 409, 409]
    assert {a.json()["error"]["code"] for a in answers} == {"conversation_busy"}
    assert browser.post(f"/conversations/{public_id}/messages", {"text": "chào"}).status_code != 409


def test_the_turn_limit_is_checked_while_the_conversation_lock_is_held(rc, world):
    harness = build_harness(rc, [text_reply("ok")] * 2)
    runtime = harness.core.runtime
    browser = harness.browser()
    public_id = open_anonymous(browser)
    seen: list[bool] = []
    original = conversation_service.assert_turn_available

    def spy(session, conversation):
        from helpdesk.core.db import conversation_lock

        try:
            with conversation_lock(rc.engine, conversation.id, timeout=0.05):
                seen.append(False)
        except Exception:
            seen.append(True)
        original(session, conversation)

    conversation_service.assert_turn_available = spy
    try:
        browser.post(f"/conversations/{public_id}/messages", {"text": "chào"})
    finally:
        conversation_service.assert_turn_available = original
    assert seen == [True]
    assert runtime.lock_timeout is not None


def test_a_handoff_ticket_describes_the_reason_in_words(api, world, rc):
    alice = api.browser_of(world.alice)
    public_id = alice.post("/conversations").json()["public_id"]
    number = alice.post(f"/conversations/{public_id}/handoff").json()["ticket_number"]

    description = api.browser_of(world.dave).get(f"/desk/tickets/{number}").json()["description"]

    assert "user_requested" not in description
    assert "người dùng yêu cầu gặp nhân viên IT" in description
