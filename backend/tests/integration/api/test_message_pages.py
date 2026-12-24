import pytest
from access_rows import conversation_for

from helpdesk.models.conversations import Message


@pytest.fixture
def conversation(owner_session, world):
    return conversation_for(owner_session, world.alice)


def add_messages(session, conversation, rows: list[tuple[int, str, str]]) -> None:
    for seq, role, content in rows:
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


def page(api, world, conversation, **query):
    parts = "&".join(f"{key}={value}" for key, value in query.items())
    url = f"/conversations/{conversation.public_id}/messages" + (f"?{parts}" if parts else "")
    return api.browser_of(world.alice).get(url)


def seqs(response) -> list[int]:
    return [m["seq"] for m in response.json()["items"]]


def test_before_seq_pages_back_from_the_newest_to_the_start(
    api, world, conversation, owner_session
):
    add_messages(owner_session, conversation, [(seq, "user", f"tin {seq}") for seq in range(1, 8)])

    first = page(api, world, conversation, limit=3)
    second = page(api, world, conversation, limit=3, before_seq=seqs(first)[0])
    third = page(api, world, conversation, limit=3, before_seq=seqs(second)[0])

    assert (seqs(first), first.json()["has_more"]) == ([5, 6, 7], True)
    assert (seqs(second), second.json()["has_more"]) == ([2, 3, 4], True)
    assert (seqs(third), third.json()["has_more"]) == ([1], False)


def test_hidden_messages_neither_count_nor_make_has_more_wrong(
    api, world, conversation, owner_session
):
    add_messages(
        owner_session,
        conversation,
        [
            (1, "user", "một"),
            (2, "assistant", ""),
            (3, "assistant", "  \n "),
            (4, "tool", "kết quả"),
            (5, "assistant", "hai"),
            (6, "assistant", ""),
            (7, "user", "ba"),
        ],
    )

    newest = page(api, world, conversation, limit=2)
    oldest = page(api, world, conversation, limit=2, before_seq=5)
    only_hidden_before = page(api, world, conversation, limit=1, before_seq=2)
    hidden_run_before = page(api, world, conversation, limit=1, before_seq=5)

    assert (seqs(newest), newest.json()["has_more"]) == ([5, 7], True)
    assert (seqs(oldest), oldest.json()["has_more"]) == ([1], False)
    assert (seqs(only_hidden_before), only_hidden_before.json()["has_more"]) == ([1], False)
    assert (seqs(hidden_run_before), hidden_run_before.json()["has_more"]) == ([1], False)
