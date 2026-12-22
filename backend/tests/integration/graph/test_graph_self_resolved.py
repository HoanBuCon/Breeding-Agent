"""FR-TKT-06 through the graph: the confirmed fix becomes a resolved ticket."""

from graph_support import make_graph, turn
from sqlalchemy import select

from helpdesk.agent.llm.fake import text_reply, tool_call_reply
from helpdesk.agent.toolset import build_registry
from helpdesk.models.itsm import Ticket


def test_a_confirmed_fix_is_recorded_as_a_resolved_ticket(rc, conversation, owner_session):
    arguments = {
        "category": "software",
        "subcategory": "app_error",
        "subject": "Ứng dụng họp không có tiếng",
        "description": "Không nghe được người khác.",
        "impact": "single_degraded",
        "urgency": "low",
        "steps_done": "Chọn lại đúng loa trong cài đặt.",
    }
    registry = build_registry()
    specs = [registry.get(name) for name in registry.names()]
    graph, _ = make_graph(
        rc,
        [
            tool_call_reply(("record_self_resolved_incident", arguments)),
            text_reply("Mình đã ghi nhận."),
        ],
        [spec for spec in specs if spec is not None],
    )

    out = turn(graph, rc, conversation, "được rồi, nghe bình thường lại rồi")

    assert out["reply"] == "Mình đã ghi nhận."
    ticket = owner_session.scalars(select(Ticket)).one()
    assert (ticket.status, ticket.service_code, ticket.type) == ("resolved", "SV-12", "incident")
