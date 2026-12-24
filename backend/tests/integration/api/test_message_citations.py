"""What the message list shows, and the documents an answer cites (HO-013)."""

from pathlib import Path

import pytest
from access_rows import conversation_for
from knowledge_corpus import write_doc
from sqlalchemy import select

from helpdesk.models.conversations import Conversation, Message
from helpdesk.models.documents import Document, DocumentChunk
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


def test_citations_carry_titles_in_order_of_first_appearance_on_answers_only(
    api, world, owner_session, library
):
    conversation = conversation_for(owner_session, world.alice)
    text = f"{cite(library, 'KB-002', 'KB-001')} và lại [{library['KB-002'][0]}]"
    add_message(owner_session, conversation, 1, "user", cite(library, "KB-001"))
    add_message(owner_session, conversation, 2, "assistant", text)

    response = api.browser_of(world.alice).get(f"/conversations/{conversation.public_id}/messages")

    asked, answered = response.json()["items"]
    assert asked["citations"] == []
    assert [c["document_code"] for c in answered["citations"]] == ["KB-002", "KB-001"]
    ref, ordinal, heading = library["KB-001"]
    assert answered["citations"][1] == {
        "ref": ref,
        "document_code": "KB-001",
        "ord": ordinal,
        "document_title": "Hướng dẫn công khai",
        "heading": heading,
    }


def test_a_document_the_viewer_may_not_read_is_dropped_and_its_title_is_not_leaked(
    api, world, owner_session, library
):
    conversation = conversation_for(owner_session, world.alice)  # KT: not in the KD audience
    add_message(owner_session, conversation, 1, "assistant", cite(library, "KB-001", "CS-001"))

    response = api.browser_of(world.alice).get(f"/conversations/{conversation.public_id}/messages")

    (message,) = response.json()["items"]
    assert [c["document_code"] for c in message["citations"]] == ["KB-001"]
    assert "Bảng lương bí mật" not in response.text

    theirs = conversation_for(owner_session, world.owner, "c-kd")  # in the audience
    add_message(owner_session, theirs, 1, "assistant", cite(library, "CS-001"))
    (allowed,) = assistant_messages(api.browser_of(world.owner), theirs.public_id)
    assert [c["document_title"] for c in allowed["citations"]] == ["Bảng lương bí mật"]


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
    text = f"[ZZ-999#1] [KB-001#{ordinal + 50}] [{ref}] [không phải mã] [KB-001#{'9' * 40}]"
    add_message(owner_session, conversation, 1, "assistant", text)

    (message,) = assistant_messages(api.browser_of(world.alice), conversation.public_id)

    assert [c["ref"] for c in message["citations"]] == [ref]
