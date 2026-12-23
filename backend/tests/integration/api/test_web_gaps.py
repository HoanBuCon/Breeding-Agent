"""API gaps the web client reported (HO-013): messages, citations, enums, SSE schema, replay,
approval history, desk search and pagination."""

import json
from pathlib import Path

import pytest
from access_rows import conversation_for
from api_support import add_ticket, file_access_request
from knowledge_corpus import write_doc
from pydantic import TypeAdapter
from sqlalchemy import select

from helpdesk.api.schemas.events import StreamEvent
from helpdesk.models.conversations import Conversation, ConversationEvent, Message
from helpdesk.models.documents import Document, DocumentChunk
from helpdesk.models.itsm import ApprovalRequest
from helpdesk.services.knowledge.ingest import ingest_knowledge

BODY = "# Tiêu đề\n\n## Mục một\n\nNội dung mục một.\n"


def add_message(session, conversation, seq: int, role: str, content: str) -> None:
    session.add(
        Message(
            conversation_id=conversation.id,
            seq=seq,
            role=role,
            content=content,
            created_at=conversation.started_at,
        )
    )
    session.commit()


# (8) empty assistant messages


def test_assistant_messages_without_text_are_not_listed(api, world, owner_session):
    conversation = conversation_for(owner_session, world.alice)
    add_message(owner_session, conversation, 1, "user", "Chào")
    add_message(owner_session, conversation, 2, "assistant", "")
    add_message(owner_session, conversation, 3, "assistant", "  \n ")
    add_message(owner_session, conversation, 4, "assistant", "Xin chào bạn")

    listing = api.browser_of(world.alice).get(f"/conversations/{conversation.public_id}/messages")

    assert [(m["seq"], m["role"]) for m in listing.json()["items"]] == [
        (1, "user"),
        (4, "assistant"),
    ]


# (9) structured citations


@pytest.fixture
def library(owner_session, tmp_path: Path, frozen_clock):
    """One public, one internal and one restricted (KD only) document, and the ref of each."""
    write_doc(tmp_path, "KB-001", BODY, visibility="public", title="Hướng dẫn công khai")
    write_doc(tmp_path, "KB-002", BODY, visibility="internal", title="Quy định nội bộ")
    write_doc(
        tmp_path,
        "CS-001",
        BODY,
        visibility="restricted",
        audience="[{department: KD}]",
        title="Bảng lương bí mật",
    )
    ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)
    owner_session.commit()
    refs = {}
    for code in ("KB-001", "KB-002", "CS-001"):
        chunk = (
            owner_session.execute(
                select(DocumentChunk)
                .join(Document, Document.id == DocumentChunk.document_id)
                .where(Document.code == code)
                .order_by(DocumentChunk.ord)
            )
            .scalars()
            .first()
        )
        assert chunk is not None
        refs[code] = (f"{code}#{chunk.ord}", chunk.ord, chunk.heading_path)
    return refs


def cite(library, *codes: str) -> str:
    return "Xem " + " ".join(f"[{library[code][0]}]" for code in codes)


def assistant_messages(browser, public_id: str) -> list[dict]:
    response = browser.get(f"/conversations/{public_id}/messages")
    assert response.status_code == 200, response.text
    return [m for m in response.json()["items"] if m["role"] == "assistant"]


def test_a_citation_carries_the_document_and_section_titles(api, world, owner_session, library):
    conversation = conversation_for(owner_session, world.alice)
    add_message(owner_session, conversation, 1, "assistant", cite(library, "KB-001"))

    (message,) = assistant_messages(api.browser_of(world.alice), conversation.public_id)

    ref, ordinal, heading = library["KB-001"]
    assert message["citations"] == [
        {
            "ref": ref,
            "document_code": "KB-001",
            "ord": ordinal,
            "document_title": "Hướng dẫn công khai",
            "heading": heading,
        }
    ]


def test_citations_keep_the_order_of_first_appearance_without_repeats(
    api, world, owner_session, library
):
    conversation = conversation_for(owner_session, world.alice)
    text = f"{cite(library, 'KB-002', 'KB-001')} và lại [{library['KB-002'][0]}]"
    add_message(owner_session, conversation, 1, "assistant", text)

    (message,) = assistant_messages(api.browser_of(world.alice), conversation.public_id)

    assert [c["document_code"] for c in message["citations"]] == ["KB-002", "KB-001"]


def test_a_document_the_viewer_may_not_read_is_dropped_and_its_title_is_not_leaked(
    api, world, owner_session, library
):
    conversation = conversation_for(owner_session, world.alice)  # KT: not in the KD audience
    add_message(owner_session, conversation, 1, "assistant", cite(library, "KB-001", "CS-001"))

    response = api.browser_of(world.alice).get(f"/conversations/{conversation.public_id}/messages")

    (message,) = response.json()["items"]
    assert [c["document_code"] for c in message["citations"]] == ["KB-001"]
    assert "Bảng lương bí mật" not in response.text


def test_the_audience_of_a_restricted_document_sees_it(api, world, owner_session, library):
    conversation = conversation_for(owner_session, world.owner)  # KD
    add_message(owner_session, conversation, 1, "assistant", cite(library, "CS-001"))

    (message,) = assistant_messages(api.browser_of(world.owner), conversation.public_id)

    assert [c["document_title"] for c in message["citations"]] == ["Bảng lương bí mật"]


def test_an_anonymous_conversation_gets_public_documents_only(api, world, owner_session, library):
    browser = api.browser()
    public_id = browser.post("/conversations").json()["public_id"]
    conversation = owner_session.scalars(
        select(Conversation).where(Conversation.public_id == public_id)
    ).one()
    add_message(
        owner_session, conversation, 1, "assistant", cite(library, "KB-001", "KB-002", "CS-001")
    )

    (message,) = assistant_messages(browser, public_id)

    assert [c["document_code"] for c in message["citations"]] == ["KB-001"]


def test_an_unknown_or_invalid_ref_is_dropped_quietly(api, world, owner_session, library):
    conversation = conversation_for(owner_session, world.alice)
    ref, ordinal, _ = library["KB-001"]
    text = f"[ZZ-999#1] [KB-001#{ordinal + 50}] [{ref}] [không phải mã]"
    add_message(owner_session, conversation, 1, "assistant", text)

    (message,) = assistant_messages(api.browser_of(world.alice), conversation.public_id)

    assert [c["ref"] for c in message["citations"]] == [ref]


def test_a_marker_with_an_enormous_number_does_not_break_the_history(
    api, world, owner_session, library
):
    conversation = conversation_for(owner_session, world.alice)
    ref = library["KB-001"][0]
    add_message(owner_session, conversation, 1, "assistant", f"[KB-001#{'9' * 40}] [{ref}]")

    response = api.browser_of(world.alice).get(f"/conversations/{conversation.public_id}/messages")

    assert response.status_code == 200
    assert [c["ref"] for c in response.json()["items"][0]["citations"]] == [ref]


def test_only_assistant_messages_have_citations(api, world, owner_session, library):
    conversation = conversation_for(owner_session, world.alice)
    add_message(owner_session, conversation, 1, "user", cite(library, "KB-001"))

    (message,) = (
        api.browser_of(world.alice)
        .get(f"/conversations/{conversation.public_id}/messages")
        .json()["items"]
    )

    assert message["citations"] == []


def test_a_message_without_refs_has_an_empty_list(api, world, owner_session):
    conversation = conversation_for(owner_session, world.alice)
    add_message(owner_session, conversation, 1, "assistant", "Không có nguồn nào.")

    (message,) = assistant_messages(api.browser_of(world.alice), conversation.public_id)

    assert message["citations"] == []


# (4) enums in the schema


def _resolve(schema: dict, node: dict) -> dict:
    if "$ref" in node:
        return _resolve(schema, schema["components"]["schemas"][node["$ref"].split("/")[-1]])
    for key in ("anyOf", "oneOf"):
        if key in node:
            parts = [_resolve(schema, p) for p in node[key] if p.get("type") != "null"]
            return parts[0] if len(parts) == 1 else node
    if "items" in node and node.get("type") == "array":
        return _resolve(schema, node["items"])
    return node


ENUM_FIELDS = [
    ("TicketSummaryOut", "type"),
    ("TicketSummaryOut", "category"),
    ("TicketSummaryOut", "priority"),
    ("TicketSummaryOut", "status"),
    ("TicketSummaryOut", "assigned_group"),
    ("ConversationOut", "status"),
    ("ConversationListItem", "status"),
    ("TurnOut", "ui_action"),
    ("UserOut", "role"),
    ("DemoAccountOut", "role"),
    ("PhoneMessageOut", "kind"),
    ("TicketEventOut", "event_type"),
    ("TicketEventOut", "actor_type"),
    ("ApprovalDetailOut", "action_type"),
    ("ApprovalDetailOut", "status"),
    ("ApprovalSummaryOut", "action_type"),
    ("ApprovalSummaryOut", "status"),
    ("ApprovalSummaryOut", "requester_verification"),
    ("MyTicketOut", "requester_verification"),
    ("DeskTicketOut", "requester_verification"),
    ("DeskTicketOut", "channel"),
    ("DeskTicketOut", "impact"),
    ("DeskTicketOut", "urgency"),
    ("DecisionOut", "approval_status"),
    ("DecisionOut", "ticket_status"),
    ("TicketActionOut", "status"),
    ("TicketActionOut", "priority"),
]


@pytest.mark.parametrize(("model", "field"), ENUM_FIELDS)
def test_closed_sets_are_enums_in_the_schema(api, model, field):
    schema = api.app.openapi()
    prop = schema["components"]["schemas"][model]["properties"][field]

    resolved = _resolve(schema, prop)

    assert "enum" in resolved or "const" in resolved, f"{model}.{field} is {resolved}"


def test_free_payloads_are_described(api):
    schema = api.app.openapi()["components"]["schemas"]

    assert schema["TicketEventOut"]["properties"]["payload"].get("description")
    assert schema["ApprovalSummaryOut"]["properties"]["details"].get("description")


# (3) SSE events in OpenAPI

EVENT_MODELS = (
    "ProgressEvent",
    "UiActionEvent",
    "ReplyEvent",
    "ApprovalDecidedEvent",
    "TicketStatusChangedEvent",
)


def test_stream_events_are_components_and_the_stream_response_names_them(api):
    schema = api.app.openapi()
    components = schema["components"]["schemas"]
    stream = schema["paths"]["/api/conversations/{public_id}/events"]["get"]["responses"]["200"]

    for name in EVENT_MODELS:
        assert name in components, name
        assert components[name]["properties"]["type"].get("const") or components[name][
            "properties"
        ]["type"].get("enum")
    event_schema = stream["content"]["text/event-stream"]["schema"]
    refs = {item["$ref"].split("/")[-1] for item in event_schema["oneOf"]}
    assert refs == set(EVENT_MODELS)
    assert event_schema["discriminator"]["propertyName"] == "type"


def parse_stream(text: str) -> list[tuple[str, dict]]:
    found = []
    name = None
    for line in text.splitlines():
        if line.startswith("event: "):
            name = line[len("event: ") :]
        elif line.startswith("data: "):
            found.append((name or "message", json.loads(line[len("data: ") :])))
    return found


def read_stream(browser, public_id, query: str = "", **headers) -> str:
    url = f"/api/conversations/{public_id}/events{query}"
    with browser.http.stream("GET", url, headers=headers) as r:
        assert r.status_code == 200
        return "".join(r.iter_text())


def test_events_really_sent_match_the_published_models(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": True, "note": "Đồng ý."}
    )

    sent = parse_stream(read_stream(api.browser_of(world.alice), filed.public_id))

    assert sent
    adapter = TypeAdapter(StreamEvent)
    for name, data in sent:
        assert adapter.validate_python(data).type == name


@pytest.mark.parametrize(
    "event",
    [
        {"type": "progress", "step": "tool_call", "tool": "consult_documents", "label": "x"},
        {"type": "ui_action", "action": "otp_input", "label": "Cần nhập mã"},
        {"type": "reply", "reply": "Chào", "ui_action": None},
        {"type": "reply", "reply": "Chào"},
        {"type": "reply", "reply": None, "ui_action": "otp_input"},
        {
            "type": "ticket_status_changed",
            "ticket_number": "INC-000001",
            "from_status": "new",
            "to_status": "triaged",
        },
        {
            "type": "approval_decided",
            "approval_number": "APR-000001",
            "outcome": "executed",
            "ticket_number": "INC-000001",
            "resource_code": "KD-HOPDONG",
            "resource_name": "Hợp đồng",
            "note": "Đã cấp",
        },
        {
            "type": "approval_decided",
            "approval_number": "APR-000002",
            "outcome": "rejected",
            "reason": "Hết hạn",
            "ticket_number": "INC-000002",
            "item_code": "SW-1",
            "item_name": "Phần mềm",
        },
    ],
)
def test_every_event_shape_the_code_emits_is_accepted_by_the_models(event):
    assert TypeAdapter(StreamEvent).validate_python(event).type == event["type"]


# (2) replay of outbox events


def outbox_id(owner_session) -> int:
    owner_session.expire_all()
    return owner_session.scalars(select(ConversationEvent.id)).one()


def test_the_conversation_reports_where_the_outbox_stands(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    alice = api.browser_of(world.alice)
    before = alice.get(f"/conversations/{filed.public_id}").json()
    api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": True, "note": "ok"}
    )

    after = alice.get(f"/conversations/{filed.public_id}").json()

    assert before["last_event_id"] == 0
    assert after["last_event_id"] == outbox_id(owner_session)


def test_a_new_conversation_starts_at_event_zero(api, world):
    assert api.browser().post("/conversations").json()["last_event_id"] == 0


def test_after_id_skips_the_events_the_client_has_seen(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": True, "note": "ok"}
    )
    alice = api.browser_of(world.alice)
    seen = outbox_id(owner_session)

    assert "approval_decided" in read_stream(alice, filed.public_id)  # the old behaviour stays
    assert "approval_decided" not in read_stream(alice, filed.public_id, f"?after_id={seen}")
    assert "approval_decided" in read_stream(alice, filed.public_id, f"?after_id={seen - 1}")


def test_the_reconnect_header_wins_over_the_initial_after_id(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": True, "note": "ok"}
    )
    alice = api.browser_of(world.alice)
    seen = outbox_id(owner_session)

    text = read_stream(alice, filed.public_id, "?after_id=0", **{"Last-Event-ID": str(seen)})

    assert "approval_decided" not in text


@pytest.mark.parametrize("value", ["-1", "abc", "99999999999999999999"])
def test_a_bad_after_id_is_rejected(api, world, owner_session, value):
    conversation = conversation_for(owner_session, world.alice)

    response = api.browser_of(world.alice).get(
        f"/conversations/{conversation.public_id}/events?after_id={value}"
    )

    assert response.status_code == 422


def test_after_id_does_not_open_someone_elses_conversation(api, world, owner_session):
    conversation = conversation_for(owner_session, world.alice)

    response = api.browser_of(world.bob).get(
        f"/conversations/{conversation.public_id}/events?after_id=0"
    )

    assert response.status_code == 404


# (5) approvals: kind, subject and history


def test_the_pending_list_names_the_kind_and_the_ticket_subject(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)

    (item,) = api.browser_of(world.owner).get("/approvals").json()["items"]

    assert item["action_type"] == "grant_access"
    assert item["status"] == "pending"
    assert item["ticket_subject"]
    assert item["details"].get("resource_code") == "KD-HOPDONG"
    assert "action_type" not in item["details"]
    assert item["ticket_number"] == filed.ticket_number


def decide(api, world, number, approve=True):
    return api.browser_of(world.owner).post(
        f"/approvals/{number}/decision", {"approve": approve, "note": "ok"}
    )


def test_decided_requests_are_listed_by_status_and_pending_stays_the_default(
    api, world, owner_session, rc
):
    first = file_access_request(rc, owner_session, world, public_id="c-1")
    decide(api, world, first.approval_number, approve=False)
    second = file_access_request(rc, owner_session, world, public_id="c-2")
    owner = api.browser_of(world.owner)

    default = owner.get("/approvals").json()
    history = owner.get("/approvals?status=executed&status=rejected").json()
    rejected = owner.get("/approvals?status=rejected").json()
    executed = owner.get("/approvals?status=executed").json()

    assert [i["approval_number"] for i in default["items"]] == [second.approval_number]
    assert default["pending_count"] == 1
    assert [i["approval_number"] for i in history["items"]] == [first.approval_number]
    assert history["items"][0]["status"] == "rejected"
    assert history["pending_count"] == 1  # the badge counts waiting requests whatever the filter
    assert [i["approval_number"] for i in rejected["items"]] == [first.approval_number]
    assert executed["items"] == []


def test_history_comes_newest_first_and_pending_oldest_first(api, world, owner_session, rc):
    first = file_access_request(rc, owner_session, world, public_id="c-1")
    second = file_access_request(rc, owner_session, world, public_id="c-2", requester=world.bob)
    owner = api.browser_of(world.owner)

    waiting = owner.get("/approvals?status=pending").json()["items"]
    assert [i["approval_number"] for i in waiting] == [
        first.approval_number,
        second.approval_number,
    ]
    decide(api, world, first.approval_number, approve=False)
    decide(api, world, second.approval_number, approve=False)

    history = owner.get("/approvals?status=rejected").json()["items"]
    assert [i["approval_number"] for i in history] == [
        second.approval_number,
        first.approval_number,
    ]


def test_only_the_approver_sees_the_history(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    decide(api, world, filed.approval_number)

    for who in (world.alice, world.bob, world.carol, world.dave):
        other = api.browser_of(who).get("/approvals?status=executed&status=rejected&status=pending")
        assert other.json() == {"items": [], "total": 0, "pending_count": 0}
    assert api.browser().get("/approvals?status=executed").status_code == 401


def test_an_unknown_approval_status_is_rejected(api, world):
    assert api.browser_of(world.owner).get("/approvals?status=nonsense").status_code == 422


# (6) desk search, "mine" and pagination


def test_the_desk_finds_a_ticket_by_number_or_subject_ignoring_case(api, world, rc):
    wifi = add_ticket(rc, world.alice)
    other = add_ticket(rc, world.bob, subject="Máy in hết mực", service_code="SV-14")
    dave = api.browser_of(world.dave)

    by_number = dave.get(f"/desk/tickets?q={wifi.lower()}").json()
    by_subject = dave.get("/desk/tickets?q=MÁY IN").json()
    nothing = dave.get("/desk/tickets?q=khong-co-ticket-nao").json()

    assert [r["number"] for r in by_number["items"]] == [wifi]
    assert by_number["total"] == 1
    assert [r["number"] for r in by_subject["items"]] == [other]
    assert nothing == {"items": [], "total": 0}


def test_search_text_is_not_a_pattern(api, world, rc):
    add_ticket(rc, world.alice)
    dave = api.browser_of(world.dave)

    for text in ("%", "_", "%%", "W_-Fi", "\\"):
        assert dave.get("/desk/tickets", params={"q": text}).json()["total"] == 0, text


def test_search_text_has_a_length_cap(api, world):
    dave = api.browser_of(world.dave)

    assert dave.get("/desk/tickets", params={"q": "a" * 101}).status_code == 422


def test_mine_lists_the_tickets_assigned_to_me(api, world, rc):
    mine = add_ticket(rc, world.alice)
    add_ticket(rc, world.bob, service_code="SV-14")
    taken_by_carol = add_ticket(rc, world.owner, service_code="SV-15")
    dave, carol = api.browser_of(world.dave), api.browser_of(world.carol)
    dave.post(f"/desk/tickets/{mine}/claim")
    carol.post(f"/desk/tickets/{taken_by_carol}/claim")

    mine_list = dave.get("/desk/tickets?mine=true").json()
    everyone = dave.get("/desk/tickets").json()

    assert [r["number"] for r in mine_list["items"]] == [mine]
    assert mine_list["total"] == 1
    assert everyone["total"] == 3
    assert [r["number"] for r in carol.get("/desk/tickets?mine=true").json()["items"]] == [
        taken_by_carol
    ]


def test_mine_and_search_combine_with_the_other_filters(api, world, rc):
    mine = add_ticket(rc, world.alice)
    add_ticket(rc, world.bob, subject="Máy in hết mực", service_code="SV-14")
    dave = api.browser_of(world.dave)
    dave.post(f"/desk/tickets/{mine}/claim")

    page = dave.get("/desk/tickets?mine=true&q=Wi-Fi&status=new").json()

    assert [r["number"] for r in page["items"]] == [mine]
    assert dave.get("/desk/tickets?mine=true&q=Máy in").json()["total"] == 0


def test_the_requester_list_is_a_page_with_a_total(api, world, rc):
    numbers = [add_ticket(rc, world.alice, service_code=f"SV-1{n}") for n in (2, 3, 4)]
    add_ticket(rc, world.bob)
    alice = api.browser_of(world.alice)

    everything = alice.get("/tickets").json()
    first = alice.get("/tickets?limit=2").json()
    rest = alice.get("/tickets?limit=2&offset=2").json()

    assert everything["total"] == 3
    assert {r["number"] for r in everything["items"]} == set(numbers)
    assert first["total"] == rest["total"] == 3
    assert len(first["items"]) == 2 and len(rest["items"]) == 1
    assert {r["number"] for r in first["items"] + rest["items"]} == set(numbers)
    assert alice.get("/tickets?status=closed").json() == {"items": [], "total": 0}


@pytest.mark.parametrize("path", ["/tickets", "/desk/tickets"])
@pytest.mark.parametrize("query", ["limit=0", "limit=101", "limit=-1", "offset=-1", "limit=x"])
def test_page_parameters_are_bounded(api, world, path, query):
    assert api.browser_of(world.dave).get(f"{path}?{query}").status_code == 422


def test_the_pagination_of_my_tickets_cannot_reach_other_people(api, world, rc):
    add_ticket(rc, world.bob)
    alice = api.browser_of(world.alice)

    page = alice.get("/tickets?limit=100&offset=0").json()

    assert page == {"items": [], "total": 0}


def test_mine_is_unavailable_to_employees(api, world, rc):
    add_ticket(rc, world.alice)

    assert api.browser_of(world.alice).get("/desk/tickets?mine=true").status_code == 403


# review fixes: pagination of the approval history, outbox pointer, search text, offset cap


def reject_requests(api, world, owner_session, rc, count: int) -> list[str]:
    numbers = []
    for n in range(count):
        filed = file_access_request(rc, owner_session, world, public_id=f"c-{n}")
        decide(api, world, filed.approval_number, approve=False)
        numbers.append(filed.approval_number)
    return numbers


def test_the_approval_history_is_paged_with_a_total(api, world, owner_session, rc):
    numbers = reject_requests(api, world, owner_session, rc, 3)
    owner = api.browser_of(world.owner)

    first = owner.get("/approvals?status=rejected&limit=2").json()
    second = owner.get("/approvals?status=rejected&limit=2&offset=2").json()
    beyond = owner.get("/approvals?status=rejected&limit=2&offset=4").json()

    assert first["total"] == second["total"] == beyond["total"] == 3
    assert [i["approval_number"] for i in first["items"]] == numbers[::-1][:2]
    assert [i["approval_number"] for i in second["items"]] == numbers[::-1][2:]
    assert beyond["items"] == []


def test_the_total_follows_the_status_filter_and_not_the_page(api, world, owner_session, rc):
    reject_requests(api, world, owner_session, rc, 2)
    waiting = file_access_request(rc, owner_session, world, public_id="c-9")
    owner = api.browser_of(world.owner)

    default = owner.get("/approvals?limit=1").json()
    rejected = owner.get("/approvals?status=rejected&limit=1").json()
    everything = owner.get("/approvals?status=rejected&status=pending&limit=1").json()

    assert default["total"] == 1
    assert [i["approval_number"] for i in default["items"]] == [waiting.approval_number]
    assert rejected["total"] == 2
    assert everything["total"] == 3
    assert everything["pending_count"] == 1


def test_a_stranger_gets_a_zero_total(api, world, owner_session, rc):
    reject_requests(api, world, owner_session, rc, 1)

    page = api.browser_of(world.alice).get("/approvals?status=rejected").json()

    assert page == {"items": [], "total": 0, "pending_count": 0}


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1", "limit=x"])
def test_approval_page_parameters_are_bounded(api, world, query):
    assert api.browser_of(world.owner).get(f"/approvals?{query}").status_code == 422


def test_the_first_unreported_event_is_none_until_something_waits(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    alice = api.browser_of(world.alice)
    before = alice.get(f"/conversations/{filed.public_id}").json()
    api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": True, "note": "ok"}
    )

    after = alice.get(f"/conversations/{filed.public_id}").json()

    assert before["first_unreported_event_id"] is None
    assert after["first_unreported_event_id"] == outbox_id(owner_session)


def test_a_new_conversation_has_no_unreported_event(api, world):
    assert api.browser().post("/conversations").json()["first_unreported_event_id"] is None


def test_streaming_from_before_the_first_unreported_event_shows_the_card(
    api, world, owner_session, rc
):
    filed = file_access_request(rc, owner_session, world)
    api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": True, "note": "ok"}
    )
    alice = api.browser_of(world.alice)
    opened = alice.get(f"/conversations/{filed.public_id}").json()

    from_last = read_stream(alice, filed.public_id, f"?after_id={opened['last_event_id']}")
    from_before = read_stream(
        alice, filed.public_id, f"?after_id={opened['first_unreported_event_id'] - 1}"
    )

    assert "approval_decided" not in from_last
    assert "approval_decided" in from_before


def test_reading_the_conversation_does_not_mark_events_delivered(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)
    api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": True, "note": "ok"}
    )
    alice = api.browser_of(world.alice)

    alice.get(f"/conversations/{filed.public_id}")
    alice.get(f"/conversations/{filed.public_id}")

    owner_session.expire_all()
    assert owner_session.scalars(select(ConversationEvent.delivered_at)).one() is None
    assert alice.get(f"/conversations/{filed.public_id}").json()["first_unreported_event_id"]


def test_the_pointer_is_documented_for_the_client(api):
    schema = api.app.openapi()["components"]["schemas"]["ConversationOut"]
    field = schema["properties"]["first_unreported_event_id"]

    assert "after_id" in field["description"]
    assert "before" in field["description"]


@pytest.mark.parametrize("text", ["%00", "%01", "%1f", "%7f", "a%00b"])
def test_search_text_with_control_characters_is_rejected(api, world, text):
    dave = api.browser_of(world.dave)

    assert dave.get(f"/desk/tickets?q={text}").status_code == 422


def test_search_text_with_a_tab_inside_is_rejected_not_a_server_error(api, world):
    assert api.browser_of(world.dave).get("/desk/tickets?q=a%09b").status_code == 422


@pytest.mark.parametrize("path", ["/tickets", "/desk/tickets", "/approvals"])
def test_offset_has_a_ceiling(api, world, path):
    browser = api.browser_of(world.dave if path == "/desk/tickets" else world.owner)
    if path == "/tickets":
        browser = api.browser_of(world.alice)

    assert browser.get(f"{path}?offset=1000000").status_code == 200
    assert browser.get(f"{path}?offset=1000001").status_code == 422
    assert browser.get(f"{path}?offset={10**30}").status_code == 422


def test_a_deactivated_employee_cannot_read_the_history_at_all(api, world, owner_session):
    conversation = conversation_for(owner_session, world.alice)
    add_message(owner_session, conversation, 1, "assistant", "Xin chào")
    alice = api.browser_of(world.alice)
    world.alice.employment_status = "terminated"
    owner_session.commit()

    response = alice.get(f"/conversations/{conversation.public_id}/messages")

    assert response.status_code == 404


def test_a_handoff_ticket_describes_the_reason_in_words(api, world, rc):
    alice = api.browser_of(world.alice)
    public_id = alice.post("/conversations").json()["public_id"]
    number = alice.post(f"/conversations/{public_id}/handoff").json()["ticket_number"]

    description = api.browser_of(world.dave).get(f"/desk/tickets/{number}").json()["description"]

    assert "user_requested" not in description
    assert "người dùng yêu cầu gặp nhân viên IT" in description


@pytest.mark.parametrize("note", [None, "", "   \n\t "])
def test_a_rejection_without_a_reason_is_refused_and_the_request_stays_pending(
    api, world, owner_session, rc, note
):
    filed = file_access_request(rc, owner_session, world)
    body = {"approve": False} if note is None else {"approve": False, "note": note}

    response = api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", body
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_rejection_reason"
    owner_session.expire_all()
    assert owner_session.scalars(select(ApprovalRequest.status)).one() == "pending"


def test_a_rejection_with_a_reason_is_accepted(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)

    response = decide(api, world, filed.approval_number, approve=False)

    assert response.status_code == 200


def test_an_approval_needs_no_reason(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)

    response = api.browser_of(world.owner).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": True}
    )

    assert response.status_code == 200


def test_a_stranger_rejecting_without_a_reason_still_sees_not_found(api, world, owner_session, rc):
    filed = file_access_request(rc, owner_session, world)

    response = api.browser_of(world.alice).post(
        f"/approvals/{filed.approval_number}/decision", {"approve": False}
    )

    assert response.status_code == 404


def test_the_first_unreported_event_is_the_oldest_one_still_waiting(api, world, owner_session):
    conversation = conversation_for(owner_session, world.alice)
    rows = [
        ConversationEvent(
            conversation_id=conversation.id,
            kind="approval_decided",
            payload={},
            created_at=conversation.started_at,
            delivered_at=conversation.started_at if delivered else None,
        )
        for delivered in (True, False, False)
    ]
    owner_session.add_all(rows)
    owner_session.commit()

    opened = api.browser_of(world.alice).get(f"/conversations/{conversation.public_id}").json()

    assert opened["first_unreported_event_id"] == rows[1].id
    assert opened["last_event_id"] == rows[2].id
