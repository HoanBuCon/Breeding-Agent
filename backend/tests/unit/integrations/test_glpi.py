"""The GLPI adapter against a stand-in for its HTTP API (FR-INT-02..04, 10, 13)."""

import json
from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qs

import httpx
import pytest

from helpdesk.core.config import Settings, TicketDesk
from helpdesk.core.integrations import (
    CheckOutcome,
    NoteKind,
    OutboundNote,
    OutboundTicket,
    Requester,
    SinkDataError,
    TemporarySinkError,
    UnreachableSinkError,
)
from helpdesk.integrations.glpi import GlpiTicketSink
from helpdesk.models.enums import Priority, RequesterVerification, TicketStatus

API = "/api.php/v2.3"
TICKETS = f"{API}/Assistance/Ticket"
SECRETS = ("client-secret-value", "password-value")
AN = Requester("NV0001", "Nguyễn Văn An", "annv")
ALL_RIGHTS = {"ticket": 74758, "followup": 12289, "user": 1, "itilcategory": 1}

Handler = Callable[[httpx.Request], httpx.Response | None]


def _settings() -> Settings:
    values: dict[str, Any] = {
        "db_admin_password": "x",
        "db_owner_password": "x",
        "db_app_password": "x",
        "app_secret_key": "k" * 32,
        "ticket_desk": TicketDesk.GLPI,
        "glpi_base_url": "http://glpi.test/",
        "glpi_client_id": "client",
        "glpi_client_secret": SECRETS[0],
        "glpi_username": "svc",
        "glpi_password": SECRETS[1],
    }
    return Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]


class Server:
    """Answers tokens by itself; ``answer`` decides everything else."""

    def __init__(self, answer: Handler | None = None) -> None:
        self.answer = answer or (lambda request: None)
        self.requests: list[httpx.Request] = []
        self.tokens = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        response = self.answer(request)
        if response is not None:
            return response
        if request.url.path == "/api.php/token":
            self.tokens += 1
            return httpx.Response(200, json={"access_token": f"token-{self.tokens}"})
        if request.url.path == f"{API}/Session":
            return httpx.Response(200, json={"active_profile": {"rights": ALL_RIGHTS}})
        if request.url.path == "/api.php":
            return httpx.Response(200, json={"api_versions": [{"version": "2.3.0"}]})
        return httpx.Response(200, json=[])

    def sink(self) -> GlpiTicketSink:
        return GlpiTicketSink(_settings(), transport=httpx.MockTransport(self))


def _on(path: str, response: httpx.Response | Exception, method: str = "GET") -> Handler:
    def answer(request: httpx.Request) -> httpx.Response | None:
        if request.url.path != path or request.method != method:
            return None
        if isinstance(response, Exception):
            raise response
        return response

    return answer


def _ticket(**changes: Any) -> OutboundTicket:
    values: dict[str, Any] = {
        "reference": "INC-000007",
        "subject": "Lỗi <script>\n & máy",
        "description": "  <b>đậm</b> & x\r\ndòng 2\n",
        "ai_summary": "<img src=x>",
        "type": "incident",
        "category": "network",
        "subcategory": "vpn_connect",
        "priority": "P1",
        "status": "triaged",
        "requester": AN,
        "verification": "session",
    }
    return OutboundTicket(**{**values, **changes})


def _row(**changes: Any) -> dict[str, Any]:
    row = {
        "id": 5,
        "external_id": "INC-000007",
        "name": "n",
        "content": "c",
        "type": 1,
        "priority": 5,
        "status": {"id": 2},
        "category": None,
        "team": [
            {"id": 8, "role": "requester", "type": "User"},
            {"id": 9, "role": "assigned", "type": "User"},
        ],
        "is_deleted": False,
    }
    return {**row, **changes}


def test_text_is_escaped_and_the_title_holds_no_markup() -> None:
    fields = Server().sink().render(_ticket()).fields

    assert fields["title"] == "Lỗi \u2039script\u203a & máy"
    body = str(fields["body"])
    assert "&lt;b&gt;đậm&lt;/b&gt; &amp; x<br>dòng 2" in body
    assert "Tóm tắt của AI (chưa kiểm chứng):<br>&lt;img src=x&gt;" in body
    assert "<" not in body.replace("<br>", "")
    assert "\r" not in body and "\n" not in body
    assert body.startswith("Người yêu cầu: NV0001 Nguyễn Văn An<br>")
    assert (fields["type"], fields["priority"], fields["status"]) == (1, 5, 2)


def test_every_status_priority_and_verification_has_a_value() -> None:
    sink = Server().sink()

    closing = {
        status.value for status in TicketStatus if sink.render(_ticket(status=status.value)).closes
    }
    for priority in Priority:
        sink.render(_ticket(priority=priority.value))
    for verification in RequesterVerification:
        sink.render(_ticket(verification=verification.value, requester=None))

    assert closing == {"closed", "rejected", "cancelled"}


def test_the_category_is_set_only_when_exactly_one_has_the_name() -> None:
    def categories(request: httpx.Request) -> httpx.Response | None:
        if request.url.path != f"{API}/Dropdowns/ITILCategory":
            return None
        wanted = request.url.params["filter"]
        rows = [{"id": 3, "name": "Network"}] if '"network"' in wanted else []
        return httpx.Response(200, json=rows)

    assert Server(categories).sink().render(_ticket()).fields["category"] == 3
    assert "category" not in Server().sink().render(_ticket()).fields


def test_a_token_is_kept_and_renewed_once_when_refused() -> None:
    expired = {"token-1"}

    def refuse(request: httpx.Request) -> httpx.Response | None:
        token = request.headers.get("Authorization", "").removeprefix("Bearer ")
        if token in expired:
            return httpx.Response(400, json={"title": "Invalid OAuth token"})
        return None

    server = Server(refuse)
    sink = server.sink()
    sink.find_by_reference("INC-000001")
    sink.find_by_reference("INC-000002")

    assert server.tokens == 2
    expired.add("token-2")
    expired.add("token-3")
    with pytest.raises(UnreachableSinkError, match="token"):
        sink.find_by_reference("INC-000003")
    assert server.tokens == 3


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        (httpx.ConnectError("refused"), UnreachableSinkError),
        (httpx.ReadTimeout("slow"), TemporarySinkError),
        (httpx.Response(500), TemporarySinkError),
        (httpx.Response(503), UnreachableSinkError),
        (httpx.Response(429), UnreachableSinkError),
        (httpx.Response(302, headers={"Location": "http://elsewhere/"}), UnreachableSinkError),
        (httpx.Response(403, json={"status": "ERROR_RIGHT_MISSING"}), SinkDataError),
        (httpx.Response(200, text="<html>"), SinkDataError),
        (httpx.Response(200, json=[{"external_id": "INC-000001"}]), SinkDataError),
    ],
)
def test_failures_are_told_apart(answer: Any, expected: type[Exception]) -> None:
    server = Server(_on(TICKETS, answer))

    with pytest.raises(expected) as raised:
        server.sink().find_by_reference("INC-000001")

    assert type(raised.value) is expected
    assert all(secret not in str(raised.value) for secret in SECRETS)


def test_a_refused_login_blames_no_ticket_and_names_no_secret() -> None:
    refused = httpx.Response(400, json={"error": "invalid_grant", "error_description": "x"})
    server = Server(_on("/api.php/token", refused, "POST"))

    with pytest.raises(UnreachableSinkError, match="invalid_grant") as raised:
        server.sink().begin_cycle()

    assert all(secret not in str(raised.value) for secret in SECRETS)
    form = parse_qs(server.requests[0].content.decode())
    assert form["grant_type"] == ["password"]


def test_a_search_returns_only_records_that_really_match() -> None:
    rows = [_row(), _row(id=6, external_id="INC-000008")]
    complete = httpx.Response(200, json=rows, headers={"Content-Range": "0-1/2"})
    partial = httpx.Response(206, json=rows, headers={"Content-Range": "0-1/900"})

    (found,) = Server(_on(TICKETS, complete)).sink().find_by_reference("INC-000007")

    assert (found.id, found.requester_ids, found.is_closed) == ("5", frozenset({"8"}), False)
    with pytest.raises(UnreachableSinkError, match="bộ lọc"):
        Server(_on(TICKETS, partial)).sink().find_by_reference("INC-000007")


def test_read_reports_a_closed_a_deleted_and_a_missing_ticket() -> None:
    closed = httpx.Response(200, json=_row(status={"id": 6}, is_deleted=True))
    found = Server(_on(f"{TICKETS}/5", closed)).sink().read("5")

    assert found is not None and found.is_closed and found.is_deleted
    assert Server(_on(f"{TICKETS}/5", httpx.Response(404))).sink().read("5") is None


def _user(**changes: Any) -> dict[str, Any]:
    return {
        "id": 8,
        "username": "annv",
        "is_active": True,
        "is_deleted": False,
        "registration_number": None,
        **changes,
    }


@pytest.mark.parametrize(
    ("users", "person_id"),
    [
        ([_user()], "8"),
        ([_user(registration_number="NV0001")], "8"),
        ([_user(registration_number="NV0099")], None),
        ([_user(is_active=False)], None),
        ([_user(is_deleted=True)], None),
        ([_user(), _user(id=9)], None),
        ([_user(username="annv2")], None),
    ],
)
def test_a_person_is_matched_only_when_it_is_certainly_them(
    users: list[dict[str, Any]], person_id: str | None
) -> None:
    server = Server(_on(f"{API}/Administration/User", httpx.Response(200, json=users)))

    assert server.sink().find_person(AN) == person_id


def test_nobody_is_searched_for_without_a_plain_username() -> None:
    server = Server()
    sink = server.sink()

    assert sink.find_person(Requester("NV0001", "An", None)) is None
    assert sink.find_person(Requester("NV0001", "An", 'a" or username=="b')) is None
    assert server.requests == []


def test_writes_send_the_names_glpi_knows() -> None:
    created = httpx.Response(201, json={"id": 12})
    server = Server(_on(TICKETS, created, "POST"))
    sink = server.sink()

    assert sink.create(sink.render(_ticket()).fields) == "12"

    body = json.loads(server.requests[-1].content)
    assert set(body) == {"external_id", "name", "content", "type", "priority", "status"}


def test_a_note_is_private_and_found_again_by_its_exact_marker() -> None:
    note = OutboundNote("INC-000007", 12, NoteKind.REJECTED)
    path = f"{TICKETS}/5/Timeline/Followup"
    server = Server(_on(path, httpx.Response(201, json={"id": 30}), "POST"))

    assert server.sink().add_note("5", note) == "30"
    body = json.loads(server.requests[-1].content)
    assert body["is_private"] is True

    rows = [
        {"item": {"id": 29, "content": "x [agent67:INC-000007:123]"}},
        {"item": {"id": 30, "content": body["content"]}},
    ]
    listing = Server(_on(path, httpx.Response(200, json=rows)))
    assert listing.sink().find_note("5", note) == "30"
    other = OutboundNote("INC-000007", 1, NoteKind.REJECTED)
    assert listing.sink().find_note("5", other) is None


def _outcomes(server: Server) -> dict[str, CheckOutcome]:
    return {result.item: result.outcome for result in server.sink().diagnose()}


def test_the_checks_only_read_and_say_what_they_cannot_tell() -> None:
    server = Server()

    outcomes = _outcomes(server)

    assert {r.method for r in server.requests if r.url.path != "/api.php/token"} == {"GET"}
    assert CheckOutcome.FAILED not in outcomes.values()
    assert outcomes["phiên bản GLPI"] is CheckOutcome.UNVERIFIED
    assert outcomes["thao tác ghi"] is CheckOutcome.UNVERIFIED


@pytest.mark.parametrize(
    ("answer", "failing"),
    [
        (_on("/api.php", httpx.ConnectError("x")), "kết nối GLPI"),
        (_on("/api.php/token", httpx.Response(400), "POST"), "xác thực GLPI"),
        (_on(f"{API}/Administration/User", httpx.Response(403)), "đọc người dùng"),
        (
            _on(
                f"{API}/Session",
                httpx.Response(
                    200, json={"active_profile": {"rights": {**ALL_RIGHTS, "ticket": 1030}}}
                ),
            ),
            "quyền đổi mức ưu tiên",
        ),
    ],
)
def test_the_checks_name_what_is_wrong(answer: Handler, failing: str) -> None:
    outcomes = _outcomes(Server(answer))

    assert [item for item, outcome in outcomes.items() if outcome is CheckOutcome.FAILED] == [
        failing
    ]
