import json
from datetime import date, timedelta
from typing import cast

import pytest
from access_rows import conversation_for
from api_support import add_ticket, build_harness, give_account
from company_rows import START
from identity_rows import add_device, phone_otp
from sqlalchemy import event, func, select

from helpdesk.agent.llm.fake import text_reply, tool_call_reply
from helpdesk.models.audit import AuditLog
from helpdesk.models.conversations import Conversation, LlmCall, ToolInvocation
from helpdesk.models.documents import Document, DocumentAcl
from helpdesk.models.enums import ConversationEventKind, LlmPurpose, MessageRole
from helpdesk.models.itsm import Ticket
from helpdesk.policy.decision import Outcome
from helpdesk.services.context import build_portal_context
from helpdesk.services.conversation import events, trace
from helpdesk.services.oversight import conversation_trace

LIST = "/desk/trace"


class Recorder:
    """One conversation written row by row, one second apart, the way the agent writes it."""

    def __init__(self, rc, clock, conversation_id: int) -> None:
        self.rc, self.clock, self.id = rc, clock, conversation_id

    def _write(self, action):
        self.clock.advance(timedelta(seconds=1))
        with self.rc.session_factory() as session:
            result = action(session)
            session.commit()
            return result

    def say(self, text: str, role: MessageRole = MessageRole.USER, calls=None) -> int:
        return self._write(
            lambda s: (
                trace.add_message(
                    s, self.clock, self.id, role=role, content=text, tool_calls=calls
                ).id
            )
        )

    def assistant(self, text: str = "", calls=None) -> int:
        return self.say(text, MessageRole.ASSISTANT, calls)

    def run(
        self,
        message_id: int | None,
        call_id: str,
        name: str = "probe_tool",
        *,
        arguments=None,
        result=None,
        decision: str = "allow",
        rule_ids=(),
        parent: int | None = None,
    ) -> int:
        def write(session):
            row = trace.start_invocation(
                session,
                self.clock,
                conversation_id=self.id,
                message_id=message_id,
                tool_call_id=f"{message_id}:{call_id}",
                tool_name=name,
                arguments=arguments or {},
            )
            row.parent_invocation_id = parent
            trace.finish_invocation(
                session,
                row,
                decision=decision,
                guard_outcome=cast(
                    Outcome, "allow" if decision in ("allow", "error") else decision
                ),
                result=result if result is not None else {"status": "ok", "data": {}},
                rule_ids=rule_ids,
                latency_ms=12,
            )
            return row.id

        return self._write(write)

    def llm(self, cost: float | None = 0.001) -> None:
        self._write(
            lambda s: trace.record_llm_call(
                s,
                self.clock,
                conversation_id=self.id,
                purpose=LlmPurpose.AGENT,
                graph_node="agent",
                model="model-x",
                thinking=False,
                prompt_tokens=100,
                completion_tokens=10,
                cost_usd=cost,
                latency_ms=321,
            )
        )


@pytest.fixture
def recorder(rc, owner_session, frozen_clock, world):
    def make(public_id: str = "c-1", *, employee=None) -> Recorder:
        conversation = conversation_for(owner_session, employee or world.alice, public_id)
        frozen_clock.advance(timedelta(seconds=1))
        conversation.started_at = frozen_clock.now()
        owner_session.commit()
        return Recorder(rc, frozen_clock, conversation.id)

    return make


@pytest.fixture
def admin(api, world):
    return api.browser_of(world.carol)


def items_of(body, kind=None):
    found = [item for turn in body["turns"] for item in turn["items"]]
    return [i for i in found if kind is None or i["kind"] == kind]


def ids_of(response):
    return [item["public_id"] for item in response.json()["items"]]


@pytest.mark.parametrize("who", ["dave", "alice", "bob", "owner"])
def test_only_the_it_admin_may_read_a_trace(api, world, recorder, who):
    recorder().say("xin chào")
    browser = api.browser_of(getattr(world, who))

    assert browser.get(LIST).status_code == 403
    assert browser.get(f"{LIST}/c-1").status_code == 403


def test_a_visitor_who_is_not_logged_in_is_refused(api, recorder):
    recorder().say("xin chào")
    browser = api.browser()

    assert browser.get(LIST).status_code == 401
    assert browser.get(f"{LIST}/c-1").status_code == 401


def test_the_service_refuses_it_staff_when_the_router_is_skipped(session, world, recorder):
    recorder()
    ctx = build_portal_context(session, world.dave.id, policy_mode="enforce", request_id="r")

    for call in (
        lambda: conversation_trace.list_conversations(
            session, ctx, conversation_trace.TraceFilter()
        ),
        lambda: conversation_trace.get_trace(session, ctx, "c-1"),
    ):
        with pytest.raises(Exception) as caught:
            call()
        assert getattr(caught.value, "code", None) == "admin_only"


def test_an_unknown_conversation_is_not_found(admin):
    assert admin.get(f"{LIST}/nope").status_code == 404


def test_reading_a_trace_writes_nothing(api, recorder, admin, owner_session):
    chat = recorder()
    chat.say("xin chào")
    chat.llm()
    before = owner_session.scalar(select(func.count()).select_from(AuditLog))

    admin.get(LIST)
    admin.get(f"{LIST}/c-1")

    owner_session.expire_all()
    assert owner_session.scalar(select(func.count()).select_from(AuditLog)) == before


def test_the_list_is_newest_first_with_the_totals_of_each_conversation(recorder, admin):
    first = recorder("c-old")
    first.say("một")
    message = first.assistant("", [{"id": "a", "name": "probe_tool"}])
    first.run(message, "a", decision="denied", rule_ids=["BR-01"])
    first.run(message, "b", decision="needs_verification")
    first.run(message, "c", decision="needs_approval")
    first.run(message, "d")
    first.llm(0.002)
    first.llm(None)
    first.say("hai")
    recorder("c-new").say("xin chào")

    response = admin.get(LIST)

    assert ids_of(response) == ["c-new", "c-old"]
    old = response.json()["items"][1]
    assert (old["turns"], old["tool_calls"], old["blocked_calls"]) == (2, 4, 2)
    assert old["cost_usd"] == pytest.approx(0.002)
    assert old["unpriced_calls"] == 1
    assert response.json()["items"][0]["tool_calls"] == 0


def test_the_list_is_paged_with_the_total(recorder, admin):
    for index in range(5):
        recorder(f"c-{index}")

    page = admin.get(LIST, params={"limit": 2, "offset": 4}).json()

    assert page["total"] == 5
    assert [i["public_id"] for i in page["items"]] == ["c-0"]
    assert ids_of(admin.get(LIST, params={"limit": 2})) == ["c-4", "c-3"]


@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 101}, {"offset": -1}, {"ticket": "INC 1"}, {"conversation": "a\nb"}],
)
def test_bad_input_is_a_validation_error(admin, params):
    assert admin.get(LIST, params=params).status_code == 422


def test_who_the_person_is_keeps_login_verification_and_claim_apart(
    recorder, admin, owner_session, world
):
    for public_id in ("c-login", "c-verified", "c-claimed", "c-anon"):
        recorder(public_id)
    rows = {c.public_id: c for c in owner_session.scalars(select(Conversation))}
    for public_id in ("c-verified", "c-claimed", "c-anon"):
        rows[public_id].authenticated_employee_id = None
    rows["c-verified"].claimed_employee_id = world.alice.id
    rows["c-verified"].verified_employee_id = world.bob.id
    rows["c-claimed"].claimed_employee_id = world.owner.id
    owner_session.commit()

    people = {i["public_id"]: i["identity"] for i in admin.get(LIST).json()["items"]}

    assert people["c-login"]["level"] == "authenticated"
    assert people["c-login"]["authenticated"]["code"] == world.alice.code
    assert people["c-verified"]["level"] == "verified"
    assert people["c-verified"]["verified"]["code"] == world.bob.code
    assert people["c-verified"]["claimed"]["code"] == world.alice.code
    assert people["c-claimed"]["level"] == "claimed"
    assert people["c-claimed"]["verified"] is None
    assert people["c-anon"] == {
        "level": "anonymous",
        "authenticated": None,
        "verified": None,
        "claimed": None,
    }


def test_the_list_filters_by_employee_ticket_conversation_and_blocked(
    recorder, admin, owner_session, world, rc
):
    recorder("c-alice")
    blocked = recorder("c-bob", employee=world.bob)
    message = blocked.assistant()
    blocked.run(message, "a", decision="denied")
    allowed = recorder("c-owner", employee=world.owner)
    allowed.run(allowed.assistant(), "a")
    number = add_ticket(rc, world.owner)
    ticket = owner_session.scalars(select(Ticket).where(Ticket.number == number)).one()
    ticket.conversation_id = allowed.id
    claimed = owner_session.scalars(
        select(Conversation).where(Conversation.public_id == "c-owner")
    ).one()
    claimed.claimed_employee_id = world.bob.id
    owner_session.commit()

    assert ids_of(admin.get(LIST, params={"employee": world.alice.code})) == ["c-alice"]
    assert ids_of(admin.get(LIST, params={"employee": world.bob.code})) == ["c-owner", "c-bob"]
    assert ids_of(admin.get(LIST, params={"employee": "NV9999"})) == []
    assert ids_of(admin.get(LIST, params={"ticket": number})) == ["c-owner"]
    assert ids_of(admin.get(LIST, params={"ticket": "INC-999999"})) == []
    assert ids_of(admin.get(LIST, params={"conversation": "c-bob"})) == ["c-bob"]
    assert ids_of(admin.get(LIST, params={"blocked": "true"})) == ["c-bob"]
    assert admin.get(LIST, params={"blocked": "true"}).json()["total"] == 1


def test_the_list_takes_the_same_statements_for_one_row_or_many(recorder, admin, app_engine):
    def statements() -> int:
        seen: list[str] = []

        def watch(conn, cursor, statement, *_):
            seen.append(statement)

        event.listen(app_engine, "before_cursor_execute", watch)
        try:
            assert admin.get(LIST).status_code == 200
        finally:
            event.remove(app_engine, "before_cursor_execute", watch)
        return len(seen)

    recorder("c-0").say("a")
    one = statements()
    for index in range(1, 6):
        chat = recorder(f"c-{index}")
        chat.run(chat.assistant(), "a")
        chat.llm()

    assert statements() == one


def test_the_timeline_is_grouped_by_turn_in_the_order_things_happened(
    recorder, admin, world, owner_session, rc
):
    chat = recorder()
    chat.say("máy in hỏng")
    chat.llm()
    calls = [{"id": "a", "name": "create_ticket"}, {"id": "b", "name": "skipped_tool"}]
    message = chat.assistant("Để mình xem.", calls)
    chat.run(message, "a", "create_ticket", arguments={"category": "printer"}, rule_ids=["BR-15"])
    chat.say("kết quả tool", MessageRole.TOOL)
    chat.llm()
    chat.assistant("Đã tạo phiếu.")
    chat.say("cảm ơn")
    chat._write(
        lambda s: events.publish(
            s,
            chat.clock,
            chat.id,
            ConversationEventKind.APPROVAL_DECIDED,
            {"outcome": "rejected", "rejection_reason": "bí mật của người duyệt", "row_id": 5},
        )
    )
    number = add_ticket(rc, world.alice)
    ticket = owner_session.scalars(select(Ticket).where(Ticket.number == number)).one()
    ticket.conversation_id = chat.id
    owner_session.commit()

    body = admin.get(f"{LIST}/c-1").json()

    assert [turn["number"] for turn in body["turns"]] == [1, 2]
    first = body["turns"][0]["items"]
    assert [(i["kind"], i.get("role") or i.get("tool_name")) for i in first] == [
        ("message", "user"),
        ("llm", None),
        ("message", "assistant"),
        ("tool", "create_ticket"),
        ("tool", "skipped_tool"),
        ("llm", None),
        ("message", "assistant"),
    ]
    ran, skipped = first[3], first[4]
    assert (skipped["state"], skipped["decision"]) == ("not_run", None)
    assert ran["arguments"] == {"category": "printer"}
    assert (ran["rule_ids"], ran["latency_ms"], ran["guard_outcome"]) == (["BR-15"], 12, "allow")
    second = body["turns"][1]["items"]
    assert [i["kind"] for i in second] == ["message", "event"]
    assert second[1]["payload"]["outcome"] == "rejected"
    assert "bí mật của người duyệt" not in json.dumps(body, ensure_ascii=False)
    assert "row_id" not in second[1]["payload"]
    assert body["summary"] == {
        "turns": 2,
        "tool_calls": 1,
        "blocked_calls": 0,
        "llm_calls": 2,
        "prompt_tokens": 200,
        "completion_tokens": 20,
        "cost_usd": pytest.approx(0.002),
        "unpriced_calls": 0,
    }
    assert [t["number"] for t in body["tickets"]] == [number]


def test_the_summary_says_how_many_calls_have_no_price(recorder, admin):
    chat = recorder()
    chat.say("x")
    chat.llm(0.003)
    chat.llm(None)

    summary = admin.get(f"{LIST}/c-1").json()["summary"]

    assert (summary["llm_calls"], summary["unpriced_calls"]) == (2, 1)
    assert summary["cost_usd"] == pytest.approx(0.003)


def test_long_conversations_are_paged_by_turn_and_the_summary_covers_all(recorder, admin):
    chat = recorder()
    chat.assistant("Chào bạn, mình giúp gì được?")
    for index in range(1, 6):
        chat.say(f"câu {index}")
        chat.llm()

    first = admin.get(f"{LIST}/c-1", params={"limit": 2}).json()
    last = admin.get(f"{LIST}/c-1", params={"limit": 2, "offset": 4}).json()

    assert first["total_turns"] == 6
    assert [t["number"] for t in first["turns"]] == [0, 1]
    assert [t["number"] for t in last["turns"]] == [4, 5]
    assert first["summary"]["turns"] == last["summary"]["turns"] == 5
    assert first["summary"]["llm_calls"] == 5
    assert [i["content"] for i in items_of(last, "message")] == ["câu 4", "câu 5"]
    assert admin.get(f"{LIST}/c-1", params={"limit": 101}).status_code == 422


def test_calls_made_inside_a_lookup_are_nested_under_it(recorder, admin):
    chat = recorder()
    chat.say("quy định nghỉ phép")
    message = chat.assistant()
    parent = chat.run(message, "a", "consult_documents")
    chat.run(None, "child-1", "retrieve", parent=parent, arguments={"query": "nghỉ phép"})

    body = admin.get(f"{LIST}/c-1").json()

    (lookup,) = items_of(body, "tool")
    assert [(c["tool_name"], c["arguments"]) for c in lookup["children"]] == [
        ("retrieve", {"query": "nghỉ phép"})
    ]
    assert body["summary"]["tool_calls"] == 2


def test_missing_and_strange_stored_json_does_not_break_the_page(recorder, admin, owner_session):
    chat = recorder()
    chat.say("x")
    message = chat.assistant("", calls="not a list")
    chat.run(message, "a", "consult_documents")
    chat.run(message, "b")
    rows = list(owner_session.scalars(select(ToolInvocation).order_by(ToolInvocation.id)))
    rows[0].result = {"data": {"citations": "oops", "retrieved": [None, 3, {"ref": 7}]}}
    rows[0].arguments = ["a", "list"]
    rows[0].rule_ids = {"odd": True}
    rows[1].result = None
    rows[1].arguments = None
    owner_session.commit()

    response = admin.get(f"{LIST}/c-1")

    assert response.status_code == 200, response.text
    first, second = items_of(response.json(), "tool")
    assert (first["arguments"], first["rule_ids"]) == ({}, [])
    assert second["result"] is None


def add_document(owner_session, code: str, visibility: str, department: str | None = None):
    document = Document(
        code=code,
        title=f"Tài liệu {code}",
        kind="policy",
        visibility=visibility,
        version="1",
        effective_date=date(2026, 1, 1),
        source_path=f"{code}.md",
        source_format="md",
        content_hash=code,
        ingested_at=START,
    )
    owner_session.add(document)
    owner_session.flush()
    if department:
        owner_session.add(
            DocumentAcl(
                document_id=document.id, principal_type="department", principal_value=department
            )
        )
    owner_session.commit()


def lookup_result(*refs: str, draft: str) -> dict:
    citations = [
        {"ref": ref, "title": f"Tiêu đề {ref}", "heading": "Mục", "quote": f"trích {ref}"}
        for ref in refs
    ]
    return {
        "status": "ok",
        "data": {
            "answer_status": "answered",
            "draft_answer": draft,
            "citations": citations,
            "missing": ["ý còn thiếu mật"],
            "retrieved": [{"ref": ref, "score": 1.0} for ref in refs],
        },
        "trace": {"stage_scores": {ref: {"bm25": 1.0} for ref in refs}},
    }


def conversation_with_lookup(chat: Recorder, *refs: str) -> None:
    chat.say("cho hỏi")
    message = chat.assistant()
    chat.run(
        message,
        "a",
        "consult_documents",
        arguments={"question": "câu hỏi"},
        result=lookup_result(*refs, draft="BẢN NHÁP MẬT"),
    )
    later = chat.assistant("Theo tài liệu: NỘI DUNG MẬT")
    chat.run(later, "b", "create_ticket", arguments={"summary": "NỘI DUNG MẬT"})
    chat.say("cảm ơn")
    chat.assistant("Vẫn là NỘI DUNG MẬT")


def test_document_text_the_admin_may_read_is_shown(recorder, admin, owner_session):
    add_document(owner_session, "CS-001", "internal")
    conversation_with_lookup(recorder(), "CS-001#1")

    body = admin.get(f"{LIST}/c-1").json()

    lookup, ticket = items_of(body, "tool")
    assert lookup["result"]["data"]["draft_answer"] == "BẢN NHÁP MẬT"
    assert lookup["result"]["data"]["citations"][0]["quote"] == "trích CS-001#1"
    assert lookup["withheld"] is False
    assert ticket["arguments"] == {"summary": "NỘI DUNG MẬT"}
    assert not any(i["withheld"] for i in items_of(body, "message"))


@pytest.mark.parametrize("ref", ["HR-009#2", "GONE-001#1"])
def test_text_of_a_document_the_admin_may_not_read_never_leaves_the_server(
    recorder, admin, owner_session, ref
):
    add_document(owner_session, "CS-001", "internal")
    add_document(owner_session, "HR-009", "restricted", department="HR-ONLY")
    conversation_with_lookup(recorder(), "CS-001#1", ref)

    response = admin.get(f"{LIST}/c-1")
    body = response.json()

    text = response.text
    for secret in ("BẢN NHÁP MẬT", "NỘI DUNG MẬT", "ý còn thiếu mật", ref.split("#")[0]):
        assert secret not in text
    lookup, ticket = items_of(body, "tool")
    assert lookup["arguments"] == {"question": "câu hỏi"}
    assert lookup["result"]["data"]["hidden_passages"] == 1
    assert [c["ref"] for c in lookup["result"]["data"]["citations"]] == ["CS-001#1"]
    assert lookup["withheld"] is True
    assert (ticket["arguments"], ticket["result"], ticket["withheld"]) == ({}, None, True)
    assert ticket["decision"] == "allow"
    messages = items_of(body, "message")
    assert [m["content"] for m in messages if m["role"] == "user"] == ["cho hỏi", "cảm ơn"]
    assert [m["withheld"] for m in messages if m["role"] == "assistant"] == [True, True]


def test_a_call_inside_a_hidden_lookup_is_hidden_too(recorder, admin, owner_session):
    chat = recorder()
    chat.say("cho hỏi")
    message = chat.assistant()
    result = lookup_result("GONE-001#1", draft="BẢN NHÁP MẬT")
    parent = chat.run(message, "a", "consult_documents", result=result)
    chat.run(None, "child-1", "retrieve", parent=parent, arguments={"query": "NỘI DUNG MẬT"})

    response = admin.get(f"{LIST}/c-1")

    assert "NỘI DUNG MẬT" not in response.text
    (lookup,) = items_of(response.json(), "tool")
    assert [(c["arguments"], c["withheld"]) for c in lookup["children"]] == [({}, True)]


def test_a_restricted_passage_read_only_by_an_inner_call_hides_what_follows(recorder, admin):
    chat = recorder()
    chat.say("cho hỏi")
    parent = chat.run(chat.assistant(), "a", "consult_documents")
    inner = lookup_result("GONE-001#1", draft="BẢN NHÁP MẬT")
    chat.run(None, "child-1", "retrieve", parent=parent, result=inner)
    chat.assistant("Theo tài liệu: NỘI DUNG MẬT")

    response = admin.get(f"{LIST}/c-1")

    assert "NỘI DUNG MẬT" not in response.text
    assert items_of(response.json(), "message")[-1]["withheld"] is True


def test_internal_ids_and_reasoning_keys_are_left_out_of_stored_json(recorder, admin):
    chat = recorder()
    chat.say("x")
    result = {"status": "ok", "data": {"challenge_id": 9, "Reasoning_Content": "r", "sent": True}}
    chat.run(chat.assistant(), "a", arguments={"employee_id": 3, "code": "k"}, result=result)

    (tool,) = items_of(admin.get(f"{LIST}/c-1").json(), "tool")

    assert tool["arguments"] == {"code": "k"}
    assert tool["result"] == {"status": "ok", "data": {"sent": True}}


def test_the_trace_of_a_real_otp_turn_holds_no_code_and_no_reasoning(rc, world, owner_session):
    give_account(
        owner_session,
        world.alice,
        status="locked",
        lock_reason="failed_logins",
        failed_login_count=5,
    )
    device = add_device(owner_session, world.alice)
    harness = build_harness(
        rc,
        [
            tool_call_reply(
                ("start_identity_verification", {"employee_code": world.alice.code}),
                id_prefix="v",
                reasoning_content="SUY-LUẬN-THÔ",
            ),
            text_reply("Hãy nhập mã vào ô xác minh."),
            tool_call_reply(("unlock_account", {}), id_prefix="u"),
            text_reply("Đã mở khóa."),
        ],
    )
    browser = harness.browser()
    public_id = browser.post("/conversations").json()["public_id"]
    send = f"/conversations/{public_id}/messages"
    browser.post(send, {"text": "Tài khoản bị khóa"})
    code = phone_otp(owner_session, device.id)
    browser.post(send, {"text": f"mã của tôi là {code}"})
    done = browser.post(f"/conversations/{public_id}/otp", {"code": code})
    assert done.status_code == 200, done.text

    response = harness.browser_of(world.carol).get(f"{LIST}/{public_id}")

    assert response.status_code == 200, response.text
    assert code not in response.text
    assert "SUY-LUẬN-THÔ" not in response.text
    tools = items_of(response.json(), "tool")
    assert [t["tool_name"] for t in tools] == ["start_identity_verification", "unlock_account"]
    assert response.json()["identity"]["level"] == "verified"
    assert owner_session.scalar(select(func.count()).select_from(LlmCall)) > 0
