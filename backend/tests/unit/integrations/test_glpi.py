"""The GLPI adapter against a stand-in for its HTTP API (FR-INT-02..04, 10, 13)."""

import json
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import parse_qs

import httpx
import pytest

from helpdesk.core.config import Settings, TicketDesk
from helpdesk.core.integrations import (
    CheckOutcome,
    ExternalAccount,
    NoteKind,
    OutboundNote,
    OutboundTicket,
    Requester,
    SinkDataError,
    TemporarySinkError,
    UnreachableSinkError,
)
from helpdesk.integrations.glpi import MAX_COMMENT_CHARS, GlpiTicketSink
from helpdesk.models.enums import Priority, RequesterVerification, TicketStatus

API = "/api.php/v2.3"
TICKETS = f"{API}/Assistance/Ticket"
SECRETS = ("client-secret-value", "password-value")
AN = Requester("NV0001", "Nguyễn Văn An", "annv")
SERVICE_USER = 7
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
            session = {"user_id": SERVICE_USER, "active_profile": {"rights": ALL_RIGHTS}}
            return httpx.Response(200, json=session)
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
        "date_mod": "2026-12-23T16:02:29+00:00",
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

    own = {"id": SERVICE_USER}
    rows = [
        {"item": {"id": 28, "content": body["content"], "user": {"id": 4}}},
        {"item": {"id": 29, "content": "x [agent67:INC-000007:123]", "user": own}},
        {"item": {"id": 30, "content": body["content"], "user": own}},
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


def _timeline(followups: list[dict[str, Any]], solutions: list[dict[str, Any]]) -> Server:
    def answer(request: httpx.Request) -> httpx.Response | None:
        rows = {"Followup": followups, "Solution": solutions}
        kind = request.url.path.rsplit("/", 1)[-1]
        if kind not in rows:
            return None
        return httpx.Response(200, json=[{"item": item} for item in rows[kind]])

    return Server(answer)


def _comment(comment_id: int, content: str, **changes: Any) -> dict[str, Any]:
    return {
        "id": comment_id,
        "content": content,
        "is_private": False,
        "date": "2026-12-23T16:00:00+00:00",
        "user": {"id": 4, "name": "tech"},
        **changes,
    }


def test_only_public_comments_and_solutions_come_back_as_plain_text() -> None:
    followups = [
        _comment(
            1,
            "<p>Chào&nbsp;<b>bạn</b></p><script>alert(1)</script><br>"
            "&lt;img src=x&gt; &amp; hết\x00",
        ),
        _comment(2, "nội bộ", is_private=True),
        _comment(3, "không rõ công khai hay không", is_private=None),
    ]
    solution = _comment(2, "Đã sửa.", date=None, date_creation="2026-12-23T17:00:00+00:00")
    del solution["is_private"]

    found = _timeline(followups, [solution]).sink().public_comments("5")

    assert [(c.id, c.author_name) for c in found] == [("1", "tech"), ("solution:2", "tech")]
    assert found[0].text == "Chào bạn\n\n<img src=x> & hết"
    assert found[0].own_mark is None


def test_a_long_comment_is_cut_and_says_so() -> None:
    (found,) = _timeline([_comment(1, "ă" * 5000)], []).sink().public_comments("5")

    assert len(found.text) == MAX_COMMENT_CHARS
    assert found.text.endswith("[đã cắt bớt]")


def test_a_mark_is_believed_only_on_what_the_service_account_wrote() -> None:
    quoted = "trích [agent67:INC-000007:12]"
    own = {"id": SERVICE_USER, "name": "svc"}
    followups = [_comment(1, quoted), _comment(2, quoted, user=own)]

    found = _timeline(followups, []).sink().public_comments("5")

    assert [c.own_mark for c in found] == [None, ("INC-000007", 12)]


def test_user_text_cannot_pass_for_a_mark_of_ours() -> None:
    fake_mark = "[agent67:INC-000007:1]"
    server = Server(
        _on(f"{TICKETS}/5/Timeline/Followup", httpx.Response(201, json={"id": 30}), "POST")
    )
    sink = server.sink()

    note = OutboundNote("INC-000007", 12, NoteKind.REQUESTER_REPLY, f"xem {fake_mark}")
    sink.add_note("5", note)
    fields = sink.render(_ticket(subject=fake_mark, description=fake_mark)).fields

    (sent,) = [r for r in server.requests if r.url.path.endswith("Followup")]
    body = json.loads(sent.content)
    assert body["is_private"] is False
    assert body["content"].count("[agent67:") == 1
    assert body["content"].endswith("[agent67:INC-000007:12]")
    assert "[agent67:" not in f"{fields['title']}{fields['body']}"


def test_changes_are_read_page_by_page_from_the_time_of_the_last_one() -> None:
    def moment(n: int) -> str:
        return f"2026-12-23T10:{n // 60:02d}:{n % 60:02d}+00:00"

    rows = [_row(id=n, date_mod=moment(n)) for n in range(1, 251)]
    rows[9]["team"] = None

    def answer(request: httpx.Request) -> httpx.Response | None:
        if request.url.path != TICKETS:
            return None
        params = request.url.params
        since = params.get("filter", "date_mod=ge=2000-01-01T00:00:00+00:00").split("=ge=")[1]
        start, limit = int(params["start"]), int(params["limit"])
        found = [r for r in rows if r["date_mod"] >= since]
        return httpx.Response(200, json=found[start : start + limit])

    server = Server(answer)

    changes = server.sink().changes_since(None)

    assert [t.id for t in changes.tickets] == [str(n) for n in range(1, 251) if n != 10]
    assert changes.unreadable == ("10",)
    queries = [r.url.params for r in server.requests if r.url.path == TICKETS]
    assert {q["sort"] for q in queries} == {"date_mod:asc,id:asc"}
    assert queries[1]["filter"] == f"date_mod=ge={moment(100)}"


def test_more_tickets_than_a_page_in_one_second_are_all_read() -> None:
    rows = [_row(id=n) for n in range(1, 231)]

    def answer(request: httpx.Request) -> httpx.Response | None:
        if request.url.path != TICKETS:
            return None
        start, limit = int(request.url.params["start"]), int(request.url.params["limit"])
        return httpx.Response(200, json=rows[start : start + limit])

    assert len(Server(answer).sink().changes_since(None).tickets) == 230


def test_the_time_asked_from_always_names_its_zone() -> None:
    server = Server()
    moment = datetime(2026, 12, 23, 23, 0, tzinfo=timezone(timedelta(hours=7)))

    server.sink().changes_since(moment)

    assert server.requests[-1].url.params["filter"] == "date_mod=ge=2026-12-23T16:00:00+00:00"


def test_values_of_the_other_side_are_read_in_our_terms() -> None:
    sink = Server().sink()

    read = {s: sink.meaning({"status": s}).status for s in (1, 2, 3, 4, 5, 6)}
    urgent = [sink.meaning({"priority": p}).priority for p in (1, 2, 3, 4, 5, 6)]

    assert [read[s] for s in (1, 2, 3, 4, 5, 6)] == [
        "new", "working", "working", "waiting", "solved", "closed",
    ]  # fmt: skip
    assert urgent == ["P4", "P4", "P3", "P2", "P1", "P1"]


def test_an_account_is_read_only_when_it_can_be_used() -> None:
    def answer(request: httpx.Request) -> httpx.Response | None:
        person = request.url.path.rsplit("/", 1)[-1]
        if person == "9":
            return httpx.Response(404)
        if person in ("4", "5"):
            user = _user(id=int(person), registration_number="NV0003", is_active=person == "4")
            return httpx.Response(200, json=user)
        return None

    sink = Server(answer).sink()

    assert sink.account_of("4") == ExternalAccount("annv", "NV0003")
    assert sink.account_of("5") is None
    assert sink.account_of("9") is None
    assert sink.web_url("5") == "http://glpi.test/front/ticket.form.php?id=5"
