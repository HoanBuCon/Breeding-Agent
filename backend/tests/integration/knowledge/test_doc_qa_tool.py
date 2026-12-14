import json
from pathlib import Path

import pytest
from company_rows import run_context
from knowledge_corpus import add_departments, write_doc
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from helpdesk.agent.doc_qa import QUOTE_MAX_CHARS, DocQa
from helpdesk.agent.llm.fake import FakeProvider, text_reply
from helpdesk.agent.llm.provider import Usage
from helpdesk.agent.tools.documents import ConsultDocumentsArgs, build_consult_documents_tool
from helpdesk.agent.tools.registry import ToolEnv, ToolRegistry
from helpdesk.core.clock import FrozenClock
from helpdesk.core.config import Settings
from helpdesk.core.rng import SeededRng
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.knowledge.ingest import ingest_knowledge

pytestmark = pytest.mark.db

ANONYMOUS = ActionContext(channel="agent", conversation_id=1)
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
def env_and_tool(
    owner_session: Session,
    session: Session,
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
    ingest_knowledge(owner_session, tmp_path, clock=frozen_clock)
    owner_session.commit()
    rc = run_context(settings, app_engine, frozen_clock, seeded_rng)
    provider = FakeProvider([REPLY])
    tool = build_consult_documents_tool(DocQa(provider, rc))
    env = ToolEnv(
        session, ANONYMOUS, PolicyEngine(frozen_clock), frozen_clock, seeded_rng, settings
    )
    return env, tool, provider


def test_the_tool_is_a_registrable_read_tool_open_to_anonymous_users(env_and_tool) -> None:
    _, tool, _ = env_and_tool

    registry = ToolRegistry([tool])

    assert registry.names() == ("consult_documents",)
    assert (tool.access, tool.required_identity) == ("read", "anon")
    properties = registry.schemas()[0].parameters["properties"]
    assert set(properties) == {"question", "purpose"}


def test_the_arguments_reject_unknown_fields_and_bad_purposes() -> None:
    with pytest.raises(ValueError):
        ConsultDocumentsArgs.model_validate({"question": "x", "purpose": "policy", "role": "admin"})
    with pytest.raises(ValueError):
        ConsultDocumentsArgs.model_validate({"question": "x", "purpose": "gossip"})
    with pytest.raises(ValueError):
        ConsultDocumentsArgs.model_validate({"question": "", "purpose": "policy"})


def test_the_outcome_carries_draft_citations_scores_and_tokens(env_and_tool) -> None:
    env, tool, _ = env_and_tool

    outcome = tool.handler(
        env, ConsultDocumentsArgs(question="quên mật khẩu", purpose="troubleshooting")
    )

    assert outcome.status == "ok"
    assert outcome.prompt_tokens == 321
    data = outcome.data
    assert data["answer_status"] == "answered"
    assert data["draft_answer"] == "Đặt lại ở cổng [KB-001#1]."
    assert [c["ref"] for c in data["citations"]] == ["KB-001#1"]
    assert set(data["citations"][0]) == {"ref", "title", "heading", "quote"}
    assert [r["ref"] for r in data["retrieved"]] == ["KB-001#1"]
    json.dumps(data)


def test_only_a_short_quote_of_a_passage_is_part_of_the_outcome(env_and_tool) -> None:
    env, tool, _ = env_and_tool

    outcome = tool.handler(
        env, ConsultDocumentsArgs(question="quên mật khẩu", purpose="troubleshooting")
    )

    quote = outcome.data["citations"][0]["quote"]
    assert len(quote) <= QUOTE_MAX_CHARS + len("...")
    assert LONG_PASSAGE.strip() not in json.dumps(outcome.data, ensure_ascii=False)


def test_a_question_only_a_restricted_document_answers_reveals_nothing_about_it(
    env_and_tool,
) -> None:
    env, tool, provider = env_and_tool

    outcome = tool.handler(env, ConsultDocumentsArgs(question="lương thưởng", purpose="policy"))

    assert outcome.status == "not_found"
    assert outcome.prompt_tokens == 0
    assert provider.calls == []
    dumped = json.dumps(outcome.data, ensure_ascii=False)
    assert "CS-001" not in dumped
    assert "Lương" not in dumped
    assert outcome.data["retrieved"] == []
