import json
from pathlib import Path

import pytest
from company_rows import run_context
from contexts import ANONYMOUS
from ingest_support import ingest
from knowledge_corpus import add_departments, write_doc
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from agent67.doc_qa import QUOTE_MAX_CHARS, DocQa
from agent67.doc_qa.lookup import run_lookup
from agent67.llm.fake import FakeProvider, text_reply
from agent67.llm.provider import Usage
from helpdesk.contract.agent_client import Turn
from helpdesk.core.clock import FrozenClock
from helpdesk.core.config import Settings
from helpdesk.core.rng import SeededRng
from helpdesk.gateway.tools.documents import DOCUMENT_TOOLS, ConsultDocumentsArgs
from helpdesk.gateway.tools.registry import ToolRegistry

pytestmark = pytest.mark.db

LONG_PASSAGE = "Vào cổng tự phục vụ để đặt lại mật khẩu. " * 20
REPLY = text_reply(
    json.dumps(
        {
            "status": "answered",
            "answer": "Đặt lại ở cổng [KB-001#1].",
            "citations": ["KB-001#1"],
            "missing": [],
        },
        ensure_ascii=False,
    ),
    usage=Usage(prompt_tokens=321),
)


@pytest.fixture
def lookup_and_provider(
    owner_session: Session,
    tmp_path: Path,
    settings: Settings,
    app_engine: Engine,
    frozen_clock: FrozenClock,
    seeded_rng: SeededRng,
):
    add_departments(owner_session)
    write_doc(
        tmp_path,
        "KB-001",
        "# Mật khẩu\n\n## Quên mật khẩu\n\n" + LONG_PASSAGE + "\n",
        visibility="public",
    )
    write_doc(
        tmp_path,
        "CS-001",
        "# Lương\n\nBảng lương thưởng bí mật.\n",
        visibility="restricted",
        audience="[{department: NS}]",
    )
    ingest(owner_session, tmp_path, clock=frozen_clock)
    owner_session.commit()
    rc = run_context(settings, app_engine, frozen_clock, seeded_rng)
    provider = FakeProvider([REPLY])
    doc_qa = DocQa(provider, rc)
    turn = Turn("token", 1, "c-1", ANONYMOUS)

    def lookup(question: str, purpose: str):
        return run_lookup(doc_qa, turn, {"question": question, "purpose": purpose})

    return lookup, provider


def test_the_tool_is_a_registrable_read_tool_open_to_anonymous_users() -> None:
    (tool,) = DOCUMENT_TOOLS

    registry = ToolRegistry([tool])

    assert registry.names() == ("consult_documents",)
    assert (tool.access, tool.required_identity) == ("read", "anon")
    properties = registry.schemas()[0].parameters["properties"]
    assert set(properties) == {"question", "purpose"}
    with pytest.raises(ValueError):  # the requester cannot be named by the model
        ConsultDocumentsArgs.model_validate({"question": "x", "purpose": "policy", "role": "admin"})


def test_the_outcome_carries_draft_citations_scores_and_tokens(lookup_and_provider) -> None:
    lookup, _ = lookup_and_provider

    outcome = lookup("quên mật khẩu", "troubleshooting")

    assert outcome.status == "ok"
    assert outcome.prompt_tokens == 321
    data = outcome.data
    assert data["answer_status"] == "answered"
    assert data["draft_answer"] == "Đặt lại ở cổng [KB-001#1]."
    assert [c["ref"] for c in data["citations"]] == ["KB-001#1"]
    assert set(data["citations"][0]) == {"ref", "title", "heading", "quote"}
    assert [r["ref"] for r in data["retrieved"]] == ["KB-001#1"]
    assert len(data["citations"][0]["quote"]) <= QUOTE_MAX_CHARS + len("...")
    assert LONG_PASSAGE.strip() not in json.dumps(data, ensure_ascii=False)


def test_a_question_only_a_restricted_document_answers_reveals_nothing_about_it(
    lookup_and_provider,
) -> None:
    lookup, provider = lookup_and_provider

    outcome = lookup("lương thưởng", "policy")

    assert outcome.status == "not_found"
    assert outcome.prompt_tokens == 0
    assert provider.calls == []
    dumped = json.dumps(outcome.data, ensure_ascii=False)
    assert "CS-001" not in dumped
    assert "Lương" not in dumped
    assert outcome.data["retrieved"] == []
