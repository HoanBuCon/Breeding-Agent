"""Ticket sink for GLPI, high-level API v2.3, tried with GLPI 12.0.3 (INTEGRATION_SRS 3.6).

GLPI is taken as it is: what it does differently from what one expects is handled here.
"""

import html
import re
from typing import Any

import httpx

from helpdesk.core.config import Settings
from helpdesk.core.integrations import (
    REFERENCE_FIELD,
    STATUS_FIELD,
    TITLE_FIELD,
    CheckOutcome,
    CheckResult,
    ExternalFields,
    ExternalTicket,
    NoteKind,
    OutboundNote,
    OutboundTicket,
    RenderedTicket,
    Requester,
    SinkDataError,
    SinkError,
    TemporarySinkError,
    UnreachableSinkError,
)

API_VERSION = "2.3"
TESTED_PRODUCT_VERSION = "12.0.x"
TIMEOUT_SECONDS = 15.0  # NFR-INT-02
_API_PATH = f"/v{API_VERSION}"
_TICKETS = "/Assistance/Ticket"
_USERS = "/Administration/User"
_CATEGORIES = "/Dropdowns/ITILCategory"
_SEARCH_LIMIT = 100

_NEW, _PROCESSING, _PENDING, _SOLVED, _CLOSED = 1, 2, 4, 5, 6
_STATUS = {
    "new": _NEW,
    "triaged": _PROCESSING,
    "in_progress": _PROCESSING,
    "pending_user": _PENDING,
    "pending_approval": _PENDING,
    "resolved": _SOLVED,
    "closed": _CLOSED,
    "rejected": _CLOSED,
    "cancelled": _CLOSED,
}
_PRIORITY = {"P1": 5, "P2": 4, "P3": 3, "P4": 2}
_INCIDENT, _REQUEST = 1, 2
_VERIFICATION = {
    "none": "chưa xác minh",
    "claimed": "tự khai, chưa xác minh",
    "otp": "đã xác minh bằng OTP",
    "session": "đã đăng nhập",
}
_NOTES = {
    NoteKind.AWAITING_APPROVAL: (
        "Ticket đang chờ phê duyệt trên Agent 67. Không xử lý cho tới khi có quyết định."
    ),
    NoteKind.APPROVED: "Yêu cầu đã được phê duyệt trên Agent 67.",
    NoteKind.REJECTED: "Đóng vì yêu cầu bị từ chối phê duyệt.",
    NoteKind.CANCELLED_BY_REQUESTER: "Đóng vì người yêu cầu đã hủy.",
    NoteKind.CANCELLED_AS_DUPLICATE: "Đóng vì trùng với một yêu cầu khác.",
    NoteKind.CANCELLED_BY_IT: "Đóng vì IT đã hủy trên Agent 67.",
    NoteKind.CANCELLED_BY_SYSTEM: "Đóng vì hệ thống tự hủy, ví dụ yêu cầu phê duyệt hết hạn.",
}

# Bits of the rights of the active profile, as GLPI 12.0.3 defines them.
_RIGHTS = (
    ("xem mọi ticket", "ticket", 1024),
    ("tạo ticket", "ticket", 4),
    ("sửa ticket", "ticket", 2),
    # Without it GLPI accepts a priority and then computes its own.
    ("đổi mức ưu tiên", "ticket", 65536),
    ("thêm bình luận vào mọi ticket", "followup", 4096),
    ("đọc bình luận nội bộ", "followup", 8192),
    ("đọc người dùng", "user", 1),
    ("đọc danh mục", "itilcategory", 1),
)

_SAFE_TERM = re.compile(r"[A-Za-z0-9._-]+")
_ERROR_CODE = re.compile(r"[A-Za-z_]{1,40}")


def _plain(text: str) -> str:
    """One line for the title, which GLPI keeps as plain text: angle brackets are replaced
    because entities would show up literally."""
    return " ".join(text.split()).replace("<", "\u2039").replace(">", "\u203a")


def _rich(text: str) -> str:
    """GLPI stores comment and description HTML as sent, so everything is escaped here. It also
    trims the start of a value and rewrites CRLF, hence both are normalised first."""
    lines = text.strip().replace("\r\n", "\n").replace("\r", "\n")
    return html.escape(lines, quote=False).replace("\n", "<br>")


def _body(ticket: OutboundTicket) -> str:
    requester = ticket.requester
    who = f"{requester.code} {requester.full_name}" if requester else "ẩn danh"
    parts = [
        f"Người yêu cầu: {who}",
        f"Mức xác minh: {_VERIFICATION[ticket.verification]}",
        f"Danh mục: {ticket.category} / {ticket.subcategory}",
        "",
        ticket.description.strip(),
    ]
    if ticket.ai_summary and ticket.ai_summary.strip():
        parts += ["", "Tóm tắt của AI (chưa kiểm chứng):", ticket.ai_summary.strip()]
    return _rich("\n".join(parts))


def _marker(note: OutboundNote) -> str:
    return f"[agent67:{note.reference}:{note.event_id}]"


def _error_code(response: httpx.Response) -> str:
    """The short code GLPI names the failure with; never its free text."""
    try:
        body = response.json()
        code = body.get("status") or body.get("error")
    except (ValueError, AttributeError):
        return ""
    return code if isinstance(code, str) and _ERROR_CODE.fullmatch(code) else ""


def _is_token_problem(response: httpx.Response) -> bool:
    if response.status_code == 401:
        return True
    # A token GLPI cannot verify is answered with 400, not 401.
    if response.status_code != 400:
        return False
    try:
        return response.json().get("title") == "Invalid OAuth token"
    except (ValueError, AttributeError):
        return False


def _raise_for(response: httpx.Response, what: str) -> None:
    status = response.status_code
    if 200 <= status < 300:
        return
    message = f"GLPI trả lời HTTP {status} {_error_code(response)} khi {what}.".replace("  ", " ")
    if status in (429, 502, 503, 504):
        raise UnreachableSinkError(message)
    if status >= 500:
        raise TemporarySinkError(message)
    if 300 <= status < 400:
        raise UnreachableSinkError(f"{message} Kiểm tra GLPI_BASE_URL.")
    raise SinkDataError(message)


def _json(response: httpx.Response, what: str) -> Any:
    try:
        return response.json()
    except ValueError as error:
        raise SinkDataError(f"GLPI trả về dữ liệu không đọc được khi {what}.") from error


def _ticket(data: Any) -> ExternalTicket:
    try:
        fields: ExternalFields = {
            REFERENCE_FIELD: data["external_id"] or "",
            TITLE_FIELD: data["name"] or "",
            "body": data["content"] or "",
            "type": int(data["type"]),
            "priority": int(data["priority"]),
            STATUS_FIELD: int(data["status"]["id"]),
        }
        if data["category"]:
            fields["category"] = int(data["category"]["id"])
        return ExternalTicket(
            id=str(data["id"]),
            fields=fields,
            requester_ids=frozenset(
                str(member["id"])
                for member in data["team"]
                if member["role"] == "requester" and member["type"] == "User"
            ),
            is_deleted=bool(data["is_deleted"]),
            is_closed=fields[STATUS_FIELD] == _CLOSED,
        )
    except (KeyError, TypeError, ValueError) as error:
        raise SinkDataError("GLPI trả về ticket thiếu trường hoặc sai kiểu.") from error


_PAYLOAD_NAMES = {
    REFERENCE_FIELD: "external_id",
    TITLE_FIELD: "name",
    "body": "content",
    "type": "type",
    "priority": "priority",
    STATUS_FIELD: "status",
    "category": "category",
}


def _payload(fields: ExternalFields) -> dict[str, Any]:
    return {_PAYLOAD_NAMES[name]: value for name, value in fields.items()}


class GlpiTicketSink:
    """One per process: it keeps the access token. Not safe for use by several threads."""

    def __init__(self, settings: Settings, *, transport: httpx.BaseTransport | None = None):
        self._root = settings.glpi_base_url.rstrip("/") + "/api.php"
        self._credentials = {
            "grant_type": "password",
            "client_id": settings.glpi_client_id,
            "client_secret": settings.glpi_client_secret.get_secret_value(),
            "username": settings.glpi_username,
            "password": settings.glpi_password.get_secret_value(),
            "scope": "api",
        }
        self._http = httpx.Client(timeout=TIMEOUT_SECONDS, transport=transport)
        self._token: str | None = None
        self._categories: dict[str, int | None] = {}
        self._people: dict[Requester, str | None] = {}

    def close(self) -> None:
        self._http.close()

    def _send(self, method: str, url: str, what: str, **kwargs: Any) -> httpx.Response:
        try:
            return self._http.request(method, url, **kwargs)
        except (httpx.ConnectError, httpx.ConnectTimeout) as error:
            raise UnreachableSinkError(f"Không kết nối được GLPI khi {what}.") from error
        except httpx.HTTPError as error:
            raise TemporarySinkError(
                f"Lỗi mạng với GLPI ({type(error).__name__}) khi {what}."
            ) from error
        except httpx.InvalidURL as error:
            raise UnreachableSinkError("GLPI_BASE_URL không hợp lệ.") from error

    def _log_in(self) -> str:
        what = "đăng nhập"
        response = self._send("POST", f"{self._root}/token", what, data=self._credentials)
        try:
            _raise_for(response, what)
            token = _json(response, what)["access_token"]
        except (SinkDataError, KeyError, TypeError) as error:
            # Nothing at all can be sent without a token.
            raise UnreachableSinkError(
                f"Đăng nhập GLPI thất bại (HTTP {response.status_code} {_error_code(response)})."
            ) from error
        return str(token)

    def _call(self, method: str, path: str, what: str, **kwargs: Any) -> httpx.Response:
        """One API call; an expired token is renewed once."""
        for _attempt in (1, 2):
            if self._token is None:
                self._token = self._log_in()
            response = self._send(
                method,
                self._root + _API_PATH + path,
                what,
                headers={"Authorization": f"Bearer {self._token}", "Accept": "application/json"},
                **kwargs,
            )
            if not _is_token_problem(response):
                return response
            self._token = None
        raise UnreachableSinkError(f"GLPI không nhận token vừa cấp khi {what}.")

    def _get(self, path: str, what: str, **kwargs: Any) -> Any:
        response = self._call("GET", path, what, **kwargs)
        _raise_for(response, what)
        return _json(response, what)

    def _write(self, method: str, path: str, what: str, body: dict[str, Any]) -> httpx.Response:
        response = self._call(method, path, what, json=body)
        _raise_for(response, what)
        return response

    def _new_id(self, path: str, what: str, body: dict[str, Any]) -> str:
        data = _json(self._write("POST", path, what, body), what)
        try:
            return str(data["id"])
        except (KeyError, TypeError) as error:
            raise SinkDataError(f"GLPI không trả về mã bản ghi khi {what}.") from error

    def _search(self, path: str, field: str, value: str, key: str, what: str) -> list[Any]:
        """Records whose ``key`` really is ``value``. GLPI ignores a filter it does not understand
        and returns everything, so every result is compared again."""
        if not _SAFE_TERM.fullmatch(value):
            return []
        response = self._call(
            "GET",
            path,
            what,
            params={"filter": f'{field}=="{value}"', "limit": _SEARCH_LIMIT},
        )
        _raise_for(response, what)
        found = _json(response, what)
        try:
            matches = [row for row in found if str(row[key] or "").casefold() == value.casefold()]
        except (KeyError, TypeError) as error:
            raise SinkDataError(f"GLPI trả về danh sách sai dạng khi {what}.") from error
        total = response.headers.get("Content-Range", "").rpartition("/")[2]
        if len(matches) != len(found) and total.isdigit() and int(total) > len(found):
            # The wanted record may be on a page not read: deciding would risk a duplicate.
            raise UnreachableSinkError(f"GLPI không áp bộ lọc khi {what}.")
        return matches

    def begin_cycle(self) -> None:
        self._categories.clear()
        self._people.clear()
        self._get("/Session", "kiểm tra phiên đăng nhập")

    def _category_id(self, name: str) -> int | None:
        if name not in self._categories:
            found = self._search(_CATEGORIES, "name", name, "name", "tìm danh mục")
            self._categories[name] = int(found[0]["id"]) if len(found) == 1 else None
        return self._categories[name]

    def render(self, ticket: OutboundTicket) -> RenderedTicket:
        status = _STATUS[ticket.status]
        fields: ExternalFields = {
            REFERENCE_FIELD: ticket.reference,
            TITLE_FIELD: _plain(ticket.subject),
            "body": _body(ticket),
            "type": _INCIDENT if ticket.type == "incident" else _REQUEST,
            "priority": _PRIORITY[ticket.priority],
            STATUS_FIELD: status,
        }
        category = self._category_id(ticket.subcategory) or self._category_id(ticket.category)
        if category is not None:
            fields["category"] = category
        return RenderedTicket(fields, closes=status == _CLOSED)

    def find_by_reference(self, reference: str) -> list[ExternalTicket]:
        found = self._search(_TICKETS, "external_id", reference, "external_id", "tìm ticket")
        return [_ticket(row) for row in found]

    def read(self, ticket_id: str) -> ExternalTicket | None:
        what = "đọc ticket"
        response = self._call("GET", f"{_TICKETS}/{ticket_id}", what)
        if response.status_code == 404:
            return None
        _raise_for(response, what)
        return _ticket(_json(response, what))

    def create(self, fields: ExternalFields) -> str:
        return self._new_id(_TICKETS, "tạo ticket", _payload(fields))

    def update(self, ticket_id: str, fields: ExternalFields) -> None:
        self._write("PATCH", f"{_TICKETS}/{ticket_id}", "sửa ticket", _payload(fields))

    def find_person(self, requester: Requester) -> str | None:
        """The one active user whose login is the person's username. A registration number that
        names somebody else rules the user out: a login can be reused across systems."""
        if requester not in self._people:
            self._people[requester] = self._look_up(requester)
        return self._people[requester]

    def _look_up(self, requester: Requester) -> str | None:
        if requester.username is None:
            return None
        found = self._search(_USERS, "username", requester.username, "username", "tìm người dùng")
        matches = [
            user
            for user in found
            if user.get("is_active")
            and not user.get("is_deleted")
            and user.get("registration_number") in (None, "", requester.code)
        ]
        return str(matches[0]["id"]) if len(matches) == 1 else None

    def add_requester(self, ticket_id: str, person_id: str) -> None:
        member = {"type": "User", "id": int(person_id), "role": "requester"}
        self._write("POST", f"{_TICKETS}/{ticket_id}/TeamMember", "gắn người yêu cầu", member)

    def find_note(self, ticket_id: str, note: OutboundNote) -> str | None:
        what = "đọc bình luận"
        rows = self._get(f"{_TICKETS}/{ticket_id}/Timeline/Followup", what)
        marker = _marker(note)
        try:
            return next(
                (str(row["item"]["id"]) for row in rows if marker in row["item"]["content"]), None
            )
        except (KeyError, TypeError) as error:
            raise SinkDataError(f"GLPI trả về bình luận sai dạng khi {what}.") from error

    def add_note(self, ticket_id: str, note: OutboundNote) -> str:
        body = {"content": _rich(f"{_NOTES[note.kind]}\n{_marker(note)}"), "is_private": True}
        return self._new_id(f"{_TICKETS}/{ticket_id}/Timeline/Followup", "thêm bình luận", body)

    def diagnose(self) -> list[CheckResult]:
        """Read-only checks of the connection, the account and its rights (FR-PLT-04)."""
        results: list[CheckResult] = []

        def check(item: str, run) -> bool:
            try:
                outcome = run() or CheckResult(item, CheckOutcome.OK)
            except SinkError as error:
                outcome = CheckResult(item, CheckOutcome.FAILED, error.message)
            results.append(outcome)
            return outcome.outcome is not CheckOutcome.FAILED

        if not check("kết nối GLPI", self._check_api_version):
            return results
        results.append(
            CheckResult(
                "phiên bản GLPI",
                CheckOutcome.UNVERIFIED,
                f"tài khoản dịch vụ không đọc được; đã thử với {TESTED_PRODUCT_VERSION}",
            )
        )
        if not check("xác thực GLPI", lambda: self._get("/Session", "đăng nhập") and None):
            return results
        for item, path in (
            ("đọc ticket", _TICKETS),
            ("đọc người dùng", _USERS),
            ("đọc danh mục", _CATEGORIES),
        ):
            check(
                item,
                lambda path=path, item=item: self._get(path, item, params={"limit": 1}) and None,
            )
        results.extend(self._check_rights())
        results.append(
            CheckResult(
                "thao tác ghi",
                CheckOutcome.UNVERIFIED,
                "tạo, sửa, gắn người yêu cầu và bình luận thật không kiểm bằng lệnh chỉ đọc",
            )
        )
        return results

    def _check_api_version(self) -> CheckResult | None:
        what = "đọc danh sách phiên bản API"
        response = self._send("GET", self._root, what)
        _raise_for(response, what)
        try:
            versions = [str(row["version"]) for row in _json(response, what)["api_versions"]]
        except (KeyError, TypeError) as error:
            raise SinkDataError("Địa chỉ này không trả lời như API của GLPI.") from error
        if not any(version.startswith(f"{API_VERSION}.") for version in versions):
            return CheckResult(
                "kết nối GLPI", CheckOutcome.WARNING, f"không thấy API {API_VERSION}"
            )
        return None

    def _check_rights(self) -> list[CheckResult]:
        try:
            rights = self._get("/Session", "đọc quyền")["active_profile"]["rights"]
            granted = {name: int(rights.get(name, 0)) for _, name, _ in _RIGHTS}
        except (SinkError, KeyError, TypeError, ValueError, AttributeError):
            return [CheckResult("quyền", CheckOutcome.UNVERIFIED, "không đọc được hồ sơ quyền")]
        return [
            CheckResult(f"quyền {label}", CheckOutcome.OK)
            if granted[name] & bit
            else CheckResult(f"quyền {label}", CheckOutcome.FAILED, "hồ sơ của tài khoản thiếu")
            for label, name, bit in _RIGHTS
        ]
