from api_support import add_phone, build_harness
from identity_rows import phone_otp
from test_conversations import CLAIM, open_anonymous, unlock_world

from helpdesk.agent.llm.fake import text_reply
from helpdesk.core.security import demo_phone_token, hash_token
from helpdesk.models.org import DeviceMessage


def secret_of(rc) -> str:
    return rc.settings.app_secret_key.get_secret_value()


def test_a_phone_shows_the_code_sent_to_its_own_device_only(rc, world, owner_session):
    device = unlock_world(owner_session, world)
    alices_token = demo_phone_token(secret_of(rc), world.alice.code)
    device.phone_token_hash = hash_token(alices_token)
    owner_session.commit()
    bobs_token = add_phone(
        owner_session, world.bob, secret=secret_of(rc), registered_at=rc.clock.now()
    )
    harness = build_harness(rc, [CLAIM, text_reply("Nhập mã vào ô xác minh.")])
    browser = harness.browser()
    public_id = open_anonymous(browser)
    browser.post(f"/conversations/{public_id}/messages", {"text": "Tài khoản NV0001 bị khóa"})
    code = phone_otp(owner_session, device.id)

    alices_phone = harness.browser().get(f"/phone/{alices_token}")
    bobs_phone = harness.browser().get(f"/phone/{bobs_token}")

    assert code in alices_phone.json()["messages"][-1]["body"]
    assert "IT không bao giờ hỏi mã này" in alices_phone.json()["messages"][-1]["body"]
    assert bobs_phone.json()["messages"] == []
    assert code not in bobs_phone.text


def test_the_phone_of_a_device_lists_its_messages_in_order(api, world, rc, owner_session):
    token = add_phone(
        owner_session, world.alice, secret=secret_of(rc), registered_at=rc.clock.now()
    )
    from sqlalchemy import select

    from helpdesk.models.org import RegisteredDevice

    device = owner_session.scalars(select(RegisteredDevice)).one()
    for body in ("Mã xác minh của bạn: 111111", "Mã xác minh của bạn: 222222"):
        owner_session.add(
            DeviceMessage(device_id=device.id, kind="otp", body=body, created_at=rc.clock.now())
        )
    owner_session.commit()
    browser = api.browser()

    page = browser.get(f"/phone/{token}").json()

    assert page["owner_code"] == world.alice.code
    assert [m["body"] for m in page["messages"]] == [
        "Mã xác minh của bạn: 111111",
        "Mã xác minh của bạn: 222222",
    ]
    newer = browser.get(f"/phone/{token}?after_id={page['messages'][0]['id']}").json()
    assert [m["body"] for m in newer["messages"]] == ["Mã xác minh của bạn: 222222"]


def test_an_unknown_token_and_a_deactivated_device_look_the_same(api, world, rc, owner_session):
    from sqlalchemy import select

    from helpdesk.models.org import RegisteredDevice

    token = add_phone(
        owner_session, world.alice, secret=secret_of(rc), registered_at=rc.clock.now()
    )
    owner_session.scalars(select(RegisteredDevice)).one().is_active = False
    owner_session.commit()
    browser = api.browser()

    gone = browser.get(f"/phone/{token}")
    unknown = browser.get("/phone/not-a-token")

    assert gone.status_code == unknown.status_code == 404
    assert gone.json() == unknown.json()


def test_there_is_no_page_that_lists_the_devices(api):
    browser = api.browser()

    assert browser.get("/phone").status_code in (404, 405)
    assert browser.get("/phone/").status_code in (404, 405)


def test_the_phone_does_not_exist_outside_demo_mode(rc, world, owner_session):
    token = add_phone(
        owner_session, world.alice, secret=secret_of(rc), registered_at=rc.clock.now()
    )

    response = build_harness(rc, demo_mode=False).browser().get(f"/phone/{token}")

    assert response.status_code == 404
