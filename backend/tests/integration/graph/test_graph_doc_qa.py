"""The real document subgraph running inside a turn of the main graph."""

import json

from graph_support import make_runtime
from knowledge_corpus import write_doc

from helpdesk.agent.doc_qa import DocQa
from helpdesk.agent.llm.fake import FakeProvider, text_reply, tool_call_reply
from helpdesk.agent.tools.documents import build_consult_documents_tool
from helpdesk.services.knowledge.ingest import ingest_knowledge

ANSWER = "Vào cổng tự phục vụ để đặt lại [KB-001#1]."


def test_the_subgraph_answers_inside_a_turn_and_its_citation_is_accepted(
    rc, conversation, owner_session, tmp_path
):
    """The main graph runs with ``durability="sync"``, which nested graphs inherit and which
    breaks one without a checkpointer unless it sets its own."""
    write_doc(
        tmp_path,
        "KB-001",
        "# Mật khẩu\n\n## Quên mật khẩu\n\nVào cổng tự phục vụ để đặt lại mật khẩu.\n",
        visibility="public",
    )
    ingest_knowledge(owner_session, tmp_path, clock=rc.clock)
    owner_session.commit()
    draft = {"status": "answered", "answer": ANSWER, "citations": ["KB-001#1"], "missing": []}
    doc_qa = DocQa(FakeProvider([text_reply(json.dumps(draft, ensure_ascii=False))]), rc)
    runtime, fake = make_runtime(
        rc,
        [
            tool_call_reply(
                (
                    "consult_documents",
                    {"question": "Quên mật khẩu thì làm gì?", "purpose": "policy"},
                )
            ),
            text_reply(ANSWER),
        ],
        [build_consult_documents_tool(doc_qa)],
    )

    result = runtime.send_message(conversation.id, "quên mật khẩu thì sao?")

    tool_answer = next(m for m in fake.calls[1].messages if m.role == "tool")
    assert '"answer_status": "answered"' in tool_answer.content
    assert result.reply == ANSWER
