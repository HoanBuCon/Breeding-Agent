import csv
import io
from datetime import UTC, datetime, timedelta
from functools import partial

import pytest
from access_rows import approvals_of, conversation_for
from api_support import add_ticket, file_access_request
from catalog_rows import add_item
from sqlalchemy import select

from helpdesk.core.clock import FrozenClock
from helpdesk.core.errors import ForbiddenError
from helpdesk.models.audit import AuditLog
from helpdesk.models.catalog import CatalogRequest
from helpdesk.models.itsm import Ticket
from helpdesk.services.context import build_portal_context
from helpdesk.services.oversight import audit_csv, audit_log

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


def test_only_the_it_admin_may_read_the_log(api, world, owner_session):
    entry(owner_session)
    refused = [(api.browser(), 401)]
    refused += [(api.browser_of(who), 403) for who in (world.dave, world.alice)]

    for browser, status in refused:
        assert browser.get(LIST).status_code == status
        assert browser.get(EXPORT).status_code == status


def test_the_service_refuses_staff_who_is_not_admin_even_when_the_router_is_skipped(session, world):
    # A full portal context: without the actor the refusal would come from that check, not the role
    ctx = build_portal_context(session, world.dave.id, policy_mode="enforce", request_id="r")
    export = partial(audit_log.export_entries, session, FrozenClock(T0))
    for read in (partial(audit_log.list_entries, session), export):
        with pytest.raises(ForbiddenError) as caught:
            read(ctx, audit_log.AuditFilter())
        assert caught.value.code == "admin_only"


def test_an_export_is_audited_after_its_rows_are_read_and_listing_is_not(
    api, world, owner_session, admin
):
    entry(owner_session, action="probe.a")
    admin.get(LIST)

    rows = read_csv(admin.get(EXPORT, params={"conversation": "gõ bừa", "order": "asc"}))
    everything = read_csv(admin.get(EXPORT))

    assert len(rows) == 1  # the header only
    exported = [r[5] for r in everything[1:]]
    assert exported.count(audit_log.EXPORT_ACTION) == 1  # the first export, not its own row
    first, second = owner_session.scalars(
        select(AuditLog).where(AuditLog.action == audit_log.EXPORT_ACTION).order_by(AuditLog.id)
    )
    assert first.actor_id == world.carol.id
    assert first.details == {
        "filter": {"conversation": "(không tồn tại)"},
        "rows": 0,
        "truncated": False,
    }
    assert second.details == {"filter": {}, "rows": len(exported), "truncated": False}


def test_entries_come_newest_first_in_a_stable_order_across_pages(api, world, owner_session, admin):
    for minute in (0, 0, 0, 1, 2):
        entry(owner_session, minute)
    only = {"action": "probe.", "limit": 2}

    pages = [admin.get(LIST, params={**only, "offset": n}).json() for n in (0, 2, 4)]
    oldest = admin.get(LIST, params={"action": "probe.", "order": "asc"}).json()["items"]

    newest_first = [item["id"] for page in pages for item in page["items"]]
    assert newest_first == sorted(newest_first, reverse=True)
    assert [item["id"] for item in oldest] == newest_first[::-1]
    assert [page["total"] for page in pages] == [5, 5, 5]


def test_bad_input_is_a_validation_error_not_a_server_error(api, world, admin):
    for params in ({"action": "ticket.%"}, {"rule_id": "x\x00"}, {"from": "yesterday"}):
        assert admin.get(LIST, params=params).status_code == 422, params
        assert admin.get(EXPORT, params=params).status_code == 422, params


def test_the_time_range_includes_the_start_excludes_the_end_and_defaults_to_vietnam_time(
    api, world, owner_session, admin
):
    for minute in (0, 10, 20):
        entry(owner_session, minute, action=f"probe.m{minute}")
    start = (T0 + timedelta(minutes=10)).isoformat()
    end = (T0 + timedelta(minutes=20)).isoformat()

    ranged = admin.get(LIST, params={"from": start, "to": end})
    local = admin.get(LIST, params={"from": "2026-01-05T15:11:00", "action": "probe."})

    assert actions(ranged) == ["probe.m10"]
    assert actions(local) == ["probe.m20"]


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
        details={"reason": "x", "challenge_id": 41, "nested": [{"employee_id": 7, "keep": 1}]},
    )

    item = admin.get(LIST, params={"action": "probe.full"}).json()["items"][0]

    assert item["actor_code"] == world.alice.code
    assert item["actor_name"] == world.alice.full_name
    assert item["target_ref"] == world.bob.code
    assert item["ticket_number"] == number
    assert item["conversation_public_id"] == "pub-88"
    assert item["rule_ids"] == ["BR-03"]
    assert item["details"] == {"reason": "x", "nested": [{"keep": 1}]}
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
    entry(owner_session, 7, action="probe.account", target_type="account", target_id=world.bob.id)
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
    assert refs["probe.account"] == world.bob.code
    assert refs["probe.gone"] is None
    assert refs["probe.untargeted"] is None
    assert refs["probe.odd"] is None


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
    monkeypatch.setattr(audit_log, "MAX_EXPORT_ROWS", 3)
    for minute in range(3):
        entry(owner_session, minute, action="probe.x")
    exact = admin.get(EXPORT, params={"action": "probe."})
    entry(owner_session, 3, action="probe.x")

    capped = admin.get(EXPORT, params={"action": "probe."})

    assert len(read_csv(exact)) == len(read_csv(capped)) == 1 + 3
    assert "x-export-truncated" not in exact.headers
    assert capped.headers["x-export-truncated"] == "1"


def test_a_cell_that_a_spreadsheet_would_run_as_a_formula_is_quoted(
    api, world, owner_session, admin
):
    starts = ["=", "+", "-", "@", "\t", "\r"]
    for minute, start in enumerate(starts):
        entry(owner_session, minute, action="probe.inj", target_type=f"{start}HYPERLINK(1)")
    entry(owner_session, 9, action="probe.inj", rule_ids=["=1+1", "BR-01"])

    rows = read_csv(admin.get(EXPORT, params={"action": "probe.", "order": "asc"}))

    records = [dict(zip(audit_csv.COLUMNS, row, strict=True)) for row in rows[1:]]
    assert [r["target_type"] for r in records[:-1]] == [f"'{s}HYPERLINK(1)" for s in starts]
    assert records[-1]["rule_ids"] == "'=1+1;BR-01"
