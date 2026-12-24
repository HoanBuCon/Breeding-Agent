"""FR-SVC-07: with Agent 67 not answering, a person can still reach a technician."""

import pytest
from api_support import ApiHarness

from helpdesk.contract.errors import ServiceUnavailableError

pytestmark = pytest.mark.db

WORDS = "Máy in tầng 3 kẹt giấy"


class _DownAgent:
    def __getattr__(self, name: str):
        def unreachable(*_args: object, **_kwargs: object):
            raise ServiceUnavailableError("assistant_unavailable", "no answer")

        return unreachable


def test_the_ticket_is_opened_and_it_reads_the_original_words(
    api: ApiHarness, world, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(api.core.chat, "agent", _DownAgent())
    browser = api.browser_of(world.alice)
    public_id = browser.post("/conversations").json()["public_id"]

    sent = browser.post(f"/conversations/{public_id}/messages", {"text": WORDS})
    handed = browser.post(f"/conversations/{public_id}/handoff")

    assert (sent.status_code, sent.json()["error"]["code"]) == (503, "assistant_unavailable")
    number = handed.json()["ticket_number"]
    assert handed.status_code == 200
    assert number
    assert browser.get(f"/conversations/{public_id}").status_code == 200
    ticket = api.browser_of(world.dave).get(f"/desk/tickets/{number}").json()
    assert ticket["requester_messages"] == [WORDS]
