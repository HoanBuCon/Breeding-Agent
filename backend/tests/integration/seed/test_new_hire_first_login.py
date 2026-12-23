"""SV-09 on the seeded company, over HTTP: HR takes on a new hire who has no device, the hire
reads the temporary password on the simulated phone and signs in, and is later offboarded."""

import re

import pytest
from api_support import ApiHarness, build_harness
from company_rows import run_context
from seed_helpers import NOW, scalar
from sqlalchemy import Engine

from helpdesk.agent.llm.fake import FAKE_MODEL
from helpdesk.core.clock import FrozenClock
from helpdesk.core.config import Settings
from helpdesk.core.rng import SeededRng
from helpdesk.services.identity.accounts import TEMP_PASSWORD_PREFIX

HR = "NV0007"
NEW_HIRE = "NV0019"
TYPED_NUMBER = "0912 345 678"
STORED_NUMBER = "+84 912 345 678"
NEW_PASSWORD = "Mat-khau-moi-2026!"


@pytest.fixture
def harness(seeded: Engine, app_engine: Engine, settings: Settings) -> ApiHarness:
    fake = settings.model_copy(update={"llm_model": FAKE_MODEL, "demo_mode": True})
    rc = run_context(fake, app_engine, FrozenClock(NOW), SeededRng("new-hire"))
    return build_harness(rc)


def phone_link(browser) -> str | None:
    accounts = browser.get("/auth/demo-accounts").json()
    return next(a["phone_token"] for a in accounts if a["employee_code"] == NEW_HIRE)


def test_a_new_hire_gets_a_phone_a_password_and_later_loses_both(harness, seeded):
    hr = harness.browser()
    assert hr.post("/auth/demo-login", {"employee_code": HR}).status_code == 200
    assert phone_link(hr) is None

    missing = hr.post(f"/people/{NEW_HIRE}/onboard")
    assert missing.json()["error"]["code"] == "no_registered_device"
    invalid = hr.post(f"/people/{NEW_HIRE}/onboard", {"phone_number": "12345"})
    assert invalid.status_code == 422

    onboarded = hr.post(f"/people/{NEW_HIRE}/onboard", {"phone_number": TYPED_NUMBER})

    assert onboarded.status_code == 200, onboarded.text
    address = scalar(
        seeded,
        "SELECT d.address FROM registered_devices d JOIN employees e ON e.id = d.employee_id "
        "WHERE e.code = 'NV0019' AND d.is_active",
    )
    assert address == STORED_NUMBER
    logged = scalar(
        seeded, "SELECT string_agg(details::text, ' ') FROM audit_log WHERE action = 'jml.onboard'"
    )
    assert "912" not in logged
    assert '"device_registered": true' in logged
    token = phone_link(hr)
    assert token is not None
    assert token not in onboarded.text
    assert token not in logged

    body = harness.browser().get(f"/phone/{token}").json()["messages"][-1]["body"]
    found = re.search(re.escape(TEMP_PASSWORD_PREFIX) + r"(\S+)", body)
    assert found
    username = next(
        a["username"]
        for a in hr.get("/auth/demo-accounts").json()
        if a["employee_code"] == NEW_HIRE
    )
    hire = harness.browser()
    signed_in = hire.post("/auth/login", {"username": username, "password": found[1]})
    assert signed_in.json()["must_change_password"] is True
    changed = hire.post(
        "/auth/change-password",
        {"current_password": found[1], "new_password": NEW_PASSWORD},
    )
    assert changed.status_code == 200, changed.text
    assert hire.get("/auth/me").json()["must_change_password"] is False

    offboarded = hr.post(f"/people/{NEW_HIRE}/offboard")

    assert offboarded.status_code == 200, offboarded.text
    assert harness.browser().get(f"/phone/{token}").status_code == 404
    assert phone_link(hr) is None
    assert hire.get("/auth/me").status_code == 401
