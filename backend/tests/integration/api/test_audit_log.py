import csv
import io
from datetime import UTC, datetime, timedelta

import pytest
from access_rows import approvals_of, conversation_for
from api_support import add_ticket, file_access_request
from catalog_rows import add_item
from sqlalchemy import event, select

from helpdesk.core.errors import ForbiddenError
from helpdesk.models.audit import AuditLog
from helpdesk.models.catalog import CatalogRequest
from helpdesk.models.itsm import Ticket
from helpdesk.services import audit_csv, audit_viewer
from helpdesk.services.context import build_portal_context

T0 = datetime(2026, 1, 5, 8, 0, tzinfo=UTC)
LIST = "/desk/audit"
EXPORT = "/desk/audit/export.csv"


def entry(owner_session, minutes=0, **values):
    defaults = {
        "ts": T0 + timedelta(minutes=minutes),
        "actor_type": "employee",
        "actor_id": None,
        "channel": "portal",
        "action": "probe.one",
        "target_type": "ticket",
        "target_id": None,
        "outcome": "success",
        "rule_ids": [],
        "details": {},
        "conversation_id": None,
        "ticket_id": None,
        "policy_mode": "enforce",
    }
    row = AuditLog(**{**defaults, **values})
    owner_session.add(row)
    owner_session.commit()
    return row


def actions(response):
    return [item["action"] for item in response.json()["items"]]


@pytest.fixture
def admin(api, world):
    return api.browser_of(world.carol)


@pytest.mark.parametrize("who", ["dave", "alice", "bob", "owner"])
def test_only_the_it_admin_may_read_the_log(api, world, owner_session, who):
    entry(owner_session)
    browser = api.browser_of(getattr(world, who))

    assert browser.get(LIST).status_code == 403
    assert browser.get(EXPORT).status_code == 403


def test_a_visitor_who_is_not_logged_in_is_refused(api, world, owner_session):
    entry(owner_session)
    browser = api.browser()

    assert browser.get(LIST).status_code == 401
    assert browser.get(EXPORT).status_code == 401


def test_the_service_refuses_staff_who_is_not_admin_even_when_the_router_is_skipped(session, world):
    # A full portal context: without the actor the refusal would come from that check, not the role
    ctx = build_portal_context(session, world.dave.id, policy_mode="enforce", request_id="r")
    for read in (audit_viewer.list_entries, audit_viewer.export_entries):
        with pytest.raises(ForbiddenError) as caught:
            read(session, ctx, audit_viewer.AuditFilter())
        assert caught.value.code == "admin_only"


def test_the_newest_entry_comes_first_and_order_can_be_reversed(api, world, owner_session, admin):
    for minute, action in enumerate(("probe.a", "probe.b", "probe.c")):
        entry(owner_session, minute, action=action)

    newest = admin.get(LIST, params={"action": "probe."})
    oldest = admin.get(LIST, params={"action": "probe.", "order": "asc"})

    assert actions(newest) == ["probe.c", "probe.b", "probe.a"]
    assert actions(oldest) == ["probe.a", "probe.b", "probe.c"]


def test_entries_of_the_same_instant_keep_a_stable_order_across_pages(
    api, world, owner_session, admin
):
    for _ in range(5):
        entry(owner_session, 0)

    only = {"action": "probe.", "limit": 2}
    first = admin.get(LIST, params=only).json()["items"]
    second = admin.get(LIST, params={**only, "offset": 2}).json()["items"]
    third = admin.get(LIST, params={**only, "offset": 4}).json()["items"]

    ids = [item["id"] for item in first + second + third]
    assert ids == sorted(ids, reverse=True)
    assert len(set(ids)) == 5


def test_paging_reports_the_total_and_stops_at_the_end(api, world, owner_session, admin):
    for minute in range(7):
        entry(owner_session, minute)

    page = admin.get(LIST, params={"action": "probe.", "limit": 3, "offset": 6}).json()

    assert page["total"] == 7
    assert len(page["items"]) == 1
    assert admin.get(LIST, params={"action": "probe.", "offset": 1000}).json()["items"] == []


@pytest.mark.parametrize(
    "params", [{"limit": 0}, {"limit": 101}, {"offset": -1}, {"offset": 1_000_001}]
)
def test_the_page_bounds_are_enforced(api, world, admin, params):
    assert admin.get(LIST, params=params).status_code == 422


@pytest.mark.parametrize(
    "params",
    [
        {"order": "sideways"},
        {"outcome": "maybe"},
        {"channel": "fax"},
        {"actor_type": "robot"},
        {"from": "yesterday"},
        {"action": "ticket.%"},
        {"action": "A B"},
        {"rule_id": "x\x00"},
        {"ticket": "INC 1"},
        {"conversation": "a\nb"},
        {"actor": "x" * 65},
    ],
)
def test_bad_input_is_a_validation_error_not_a_server_error(api, world, admin, params):
    assert admin.get(LIST, params=params).status_code == 422
    assert admin.get(EXPORT, params=params).status_code == 422


def test_the_time_range_includes_the_start_and_excludes_the_end(api, world, owner_session, admin):
    for minute in (0, 10, 20):
        entry(owner_session, minute, action=f"probe.m{minute}")
    start = (T0 + timedelta(minutes=10)).isoformat()
    end = (T0 + timedelta(minutes=20)).isoformat()

    response = admin.get(LIST, params={"from": start, "to": end})

    assert actions(response) == ["probe.m10"]


def test_a_time_without_a_zone_is_vietnam_time(api, world, owner_session, admin):
    entry(owner_session, 0, action="probe.early")

    inside = admin.get(LIST, params={"from": "2026-01-05T15:00:00", "action": "probe."})
    outside = admin.get(LIST, params={"from": "2026-01-05T15:01:00", "action": "probe."})

    assert actions(inside) == ["probe.early"]
    assert actions(outside) == []


def test_the_actor_filters_by_type_and_by_employee_code(api, world, owner_session, admin):
    entry(owner_session, 0, action="probe.agent", actor_type="agent", actor_id=world.alice.id)
    entry(owner_session, 1, action="probe.person", actor_id=world.dave.id)
    entry(owner_session, 2, action="probe.system", actor_type="system", channel="system")

    assert actions(admin.get(LIST, params={"actor_type": "agent"})) == ["probe.agent"]
    assert actions(admin.get(LIST, params={"actor": world.dave.code})) == ["probe.person"]
    assert actions(admin.get(LIST, params={"actor": "NV9999"})) == []
    assert admin.get(LIST, params={"actor": "NV9999"}).json()["total"] == 0


def test_the_channel_outcome_and_rule_filters(api, world, owner_session, admin):
    entry(
        owner_session,
        0,
        action="probe.agent_denied",
        channel="agent",
        outcome="denied",
        rule_ids=["BR-01", "SEC-03"],
    )
    entry(owner_session, 1, action="probe.portal_ok", channel="portal")
    entry(owner_session, 2, action="probe.agent_ok", channel="agent", rule_ids=["BR-02"])

    assert actions(admin.get(LIST, params={"action": "probe.", "channel": "agent"})) == [
        "probe.agent_ok",
        "probe.agent_denied",
    ]
    assert actions(admin.get(LIST, params={"action": "probe.", "outcome": "denied"})) == [
        "probe.agent_denied"
    ]
    assert actions(admin.get(LIST, params={"action": "probe.", "rule_id": "SEC-03"})) == [
        "probe.agent_denied"
    ]
    assert actions(admin.get(LIST, params={"action": "probe.", "rule_id": "SEC"})) == []


def test_the_action_filter_is_a_prefix_and_never_a_pattern(api, world, owner_session, admin):
    entry(owner_session, 0, action="ticket.assign")
    entry(owner_session, 1, action="ticket.claim")
    entry(owner_session, 2, action="ticketXclaim")
    entry(owner_session, 3, action="account.unlock")

    assert sorted(actions(admin.get(LIST, params={"action": "ticket."}))) == [
        "ticket.assign",
        "ticket.claim",
    ]
    assert actions(admin.get(LIST, params={"action": "ticket.assign"})) == ["ticket.assign"]
    assert actions(admin.get(LIST, params={"action": "t_cket"})) == []


def test_the_ticket_and_conversation_filters_use_public_codes(api, world, rc, owner_session, admin):
    number = add_ticket(rc, world.alice)
    ticket = owner_session.scalars(select(Ticket).where(Ticket.number == number)).one()
    conversation = conversation_for(owner_session, world.alice, "pub-77")
    owner_session.commit()
    entry(
        owner_session,
        5,
        action="probe.linked",
        ticket_id=ticket.id,
        conversation_id=conversation.id,
    )

    by_ticket = admin.get(LIST, params={"ticket": number})
    by_conversation = admin.get(LIST, params={"conversation": "pub-77"})

    assert "probe.linked" in actions(by_ticket)
    assert actions(by_conversation) == ["probe.linked"]
    assert admin.get(LIST, params={"ticket": "INC-999999"}).json() == {"items": [], "total": 0}
    assert admin.get(LIST, params={"conversation": "nope"}).json() == {"items": [], "total": 0}


def test_an_entry_shows_public_codes_and_names_and_never_internal_ids(
    api, world, rc, owner_session, admin
):
    number = add_ticket(rc, world.alice)
    ticket = owner_session.scalars(select(Ticket).where(Ticket.number == number)).one()
    conversation = conversation_for(owner_session, world.alice, "pub-88")
    owner_session.commit()
    entry(
        owner_session,
        5,
        action="probe.full",
        actor_type="agent",
        channel="agent",
        actor_id=world.alice.id,
        target_type="employee",
        target_id=world.bob.id,
        ticket_id=ticket.id,
        conversation_id=conversation.id,
        rule_ids=["BR-03"],
        details={"reason": "x", "challenge_id": 41, "nested": {"employee_id": 7, "keep": 1}},
    )

    item = admin.get(LIST, params={"action": "probe.full"}).json()["items"][0]

    assert item["actor_code"] == world.alice.code
    assert item["actor_name"] == world.alice.full_name
    assert item["target_ref"] == world.bob.code
    assert item["ticket_number"] == number
    assert item["conversation_public_id"] == "pub-88"
    assert item["rule_ids"] == ["BR-03"]
    assert item["details"] == {"reason": "x", "nested": {"keep": 1}}
    for key in ("actor_id", "target_id", "ticket_id", "conversation_id"):
        assert key not in item


def test_each_kind_of_target_resolves_to_its_public_code(api, world, rc, owner_session, admin):
    filed = file_access_request(rc, owner_session, world)
    approval = approvals_of(owner_session)[0]
    ticket = owner_session.scalars(select(Ticket).where(Ticket.number == filed.ticket_number)).one()
    item = add_item(owner_session, "SW-PROBE")
    request = CatalogRequest(
        employee_id=world.alice.id,
        item_id=item.id,
        justification="x",
        status="queued",
        ticket_id=ticket.id,
        created_at=T0,
        updated_at=T0,
    )
    owner_session.add(request)
    owner_session.commit()
    entry(owner_session, 1, action="probe.approval", target_type="approval", target_id=approval.id)
    entry(owner_session, 2, action="probe.item", target_type="catalog_item", target_id=item.id)
    entry(
        owner_session,
        3,
        action="probe.request",
        target_type="catalog_request",
        target_id=request.id,
    )
    entry(owner_session, 4, action="probe.gone", target_type="approval", target_id=999_999)
    entry(owner_session, 5, action="probe.untargeted", target_type="ticket", target_id=None)
    entry(owner_session, 6, action="probe.odd", target_type="something_new", target_id=3)

    refs = {
        item["action"]: item["target_ref"]
        for item in admin.get(LIST, params={"limit": 100}).json()["items"]
    }

    assert refs["access.request"] == "KD-HOPDONG"
    assert refs["probe.approval"] == filed.approval_number
    assert refs["probe.item"] == "SW-PROBE"
    assert refs["probe.request"] == filed.ticket_number
    assert refs["probe.gone"] is None
    assert refs["probe.untargeted"] is None
    assert refs["probe.odd"] is None


def count_statements(api, call) -> int:
    seen: list[str] = []

    def record(conn, cursor, statement, parameters, context, executemany):
        seen.append(statement)

    engine = api.core.rc.engine
    event.listen(engine, "before_cursor_execute", record)
    try:
        assert call().status_code == 200
    finally:
        event.remove(engine, "before_cursor_execute", record)
    return len(seen)


def fill(owner_session, world, conversation, count, start):
    for n in range(count):
        entry(
            owner_session,
            start + n,
            actor_type="agent",
            actor_id=[world.alice, world.bob, world.dave, world.owner][n % 4].id,
            target_type=["employee", "conversation", "resource"][n % 3],
            target_id=[world.bob.id, conversation.id, 1][n % 3],
            conversation_id=conversation.id,
        )


def test_the_number_of_queries_does_not_depend_on_the_number_of_entries(
    api, world, owner_session, admin
):
    conversation = conversation_for(owner_session, world.alice, "pub-q")
    owner_session.commit()
    fill(owner_session, world, conversation, 4, 0)
    admin.get(LIST)
    few = count_statements(api, lambda: admin.get(LIST, params={"limit": 100}))
    few_csv = count_statements(api, lambda: admin.get(EXPORT))

    fill(owner_session, world, conversation, 40, 100)
    many = count_statements(api, lambda: admin.get(LIST, params={"limit": 100}))
    many_csv = count_statements(api, lambda: admin.get(EXPORT))

    assert many == few
    assert many_csv == few_csv


def read_csv(response):
    assert response.content.startswith(b"\xef\xbb\xbf")
    return list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))


def test_the_csv_has_a_header_the_filtered_rows_and_download_headers(
    api, world, owner_session, admin
):
    entry(
        owner_session,
        0,
        action="probe.a",
        actor_id=world.alice.id,
        rule_ids=["BR-01", "SEC-03"],
        details={"reason": "vì sao"},
    )
    entry(owner_session, 1, action="probe.b", outcome="denied")

    response = admin.get(EXPORT, params={"action": "probe.", "outcome": "denied"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["content-disposition"] == (
        'attachment; filename="audit-log-20260105-150000.csv"'
    )
    assert "x-export-truncated" not in response.headers
    rows = read_csv(response)
    assert tuple(rows[0]) == audit_csv.COLUMNS
    assert [row[5] for row in rows[1:]] == ["probe.b"]

    everything = read_csv(admin.get(EXPORT, params={"action": "probe.", "order": "asc"}))
    first = dict(zip(audit_csv.COLUMNS, everything[1], strict=True))
    assert first["ts"] == "2026-01-05T15:00:00+07:00"
    assert first["actor_code"] == world.alice.code
    assert first["rule_ids"] == "BR-01;SEC-03"
    assert first["details"] == '{"reason": "vì sao"}'


def test_the_csv_stops_at_the_row_cap_and_says_so(api, world, owner_session, admin, monkeypatch):
    monkeypatch.setattr(audit_viewer, "MAX_EXPORT_ROWS", 3)
    for minute in range(5):
        entry(owner_session, minute, action="probe.x")

    capped = admin.get(EXPORT, params={"action": "probe."})
    exact = admin.get(EXPORT, params={"action": "probe.", "ticket": "INC-000000"})

    assert len(read_csv(capped)) == 1 + 3
    assert capped.headers["x-export-truncated"] == "1"
    assert len(read_csv(exact)) == 1
    assert "x-export-truncated" not in exact.headers


def test_the_csv_cap_is_not_exceeded_by_exactly_the_cap(
    api, world, owner_session, admin, monkeypatch
):
    monkeypatch.setattr(audit_viewer, "MAX_EXPORT_ROWS", 3)
    for minute in range(3):
        entry(owner_session, minute, action="probe.x")

    response = admin.get(EXPORT, params={"action": "probe."})

    assert len(read_csv(response)) == 1 + 3
    assert "x-export-truncated" not in response.headers


@pytest.mark.parametrize("start", ["=", "+", "-", "@", "\t", "\r"])
def test_a_cell_that_a_spreadsheet_would_run_as_a_formula_is_quoted(
    api, world, owner_session, admin, start
):
    payload = f'{start}HYPERLINK("http://evil","x")'
    entry(owner_session, 0, action="probe.inj", target_type=payload, details={"note": payload})

    rows = read_csv(admin.get(EXPORT, params={"action": "probe."}))

    cell = dict(zip(audit_csv.COLUMNS, rows[1], strict=True))["target_type"]
    assert cell == "'" + payload
    for row in rows:
        for value in row:
            assert not value.startswith(("=", "+", "-", "@", "\t", "\r"))


def test_safe_cell_leaves_ordinary_text_alone():
    assert audit_csv.safe_cell("ticket.assign") == "ticket.assign"
    assert audit_csv.safe_cell("") == ""
    assert audit_csv.safe_cell("a=b") == "a=b"


def test_no_secret_or_internal_id_reaches_the_response_or_the_csv(api, world, owner_session, admin):
    entry(
        owner_session,
        0,
        action="probe.safe",
        details={"challenge_id": 12, "employee_id": 3, "result": "ok"},
    )

    listing = admin.get(LIST, params={"action": "probe."})
    exported = admin.get(EXPORT, params={"action": "probe."}).content.decode("utf-8-sig")

    assert listing.json()["items"][0]["details"] == {"result": "ok"}
    assert "challenge_id" not in exported
    assert "employee_id" not in exported
    for text in (listing.text, exported):
        for forbidden in ("password", "token", "api_key"):
            assert forbidden not in text.lower()


def test_reading_the_log_writes_nothing(api, world, owner_session, admin):
    entry(owner_session, 0)
    before = owner_session.scalar(select(AuditLog.id).order_by(AuditLog.id.desc()).limit(1))

    admin.get(LIST)
    admin.get(EXPORT)

    owner_session.expire_all()
    after = owner_session.scalar(select(AuditLog.id).order_by(AuditLog.id.desc()).limit(1))
    assert after == before


def test_an_internal_id_inside_a_list_of_details_is_dropped_from_the_api_and_the_csv(
    api, world, owner_session, admin
):
    entry(
        owner_session,
        0,
        action="probe.listed",
        details={"items": [{"ticket_id": 5, "name": "x"}]},
    )

    listed = admin.get(LIST, params={"action": "probe."}).json()["items"][0]["details"]
    exported = admin.get(EXPORT, params={"action": "probe."}).content.decode("utf-8-sig")

    assert listed == {"items": [{"name": "x"}]}
    assert "ticket_id" not in exported
    assert '""name"": ""x""' in exported


def test_a_rule_id_that_a_spreadsheet_would_run_as_a_formula_is_quoted(
    api, world, owner_session, admin
):
    entry(owner_session, 0, action="probe.rule", rule_ids=["=1+1", "BR-01"])

    rows = read_csv(admin.get(EXPORT, params={"action": "probe."}))

    cell = dict(zip(audit_csv.COLUMNS, rows[1], strict=True))["rule_ids"]
    assert cell == "'=1+1;BR-01"


def test_an_account_target_resolves_to_the_employee_code(api, world, owner_session, admin):
    entry(owner_session, 0, action="probe.account", target_type="account", target_id=world.bob.id)

    item = admin.get(LIST, params={"action": "probe."}).json()["items"][0]

    assert item["target_ref"] == world.bob.code
