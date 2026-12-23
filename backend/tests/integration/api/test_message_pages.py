import pytest
from access_rows import conversation_for
from sqlalchemy import event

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


def alternating(count: int, first: int = 1) -> list[tuple[int, str, str]]:
    return [
        (seq, "user" if seq % 2 else "assistant", f"tin {seq}")
        for seq in range(first, first + count)
    ]


def page(api, world, conversation, **query):
    parts = "&".join(f"{key}={value}" for key, value in query.items())
    url = f"/conversations/{conversation.public_id}/messages" + (f"?{parts}" if parts else "")
    return api.browser_of(world.alice).get(url)


def seqs(response) -> list[int]:
    return [m["seq"] for m in response.json()["items"]]


def test_an_empty_history_is_an_empty_page(api, world, conversation):
    response = page(api, world, conversation)

    assert response.status_code == 200
    assert response.json() == {"items": [], "has_more": False}


def test_exactly_limit_messages_leave_nothing_more(api, world, conversation, owner_session):
    add_messages(owner_session, conversation, alternating(5))

    response = page(api, world, conversation, limit=5)

    assert seqs(response) == [1, 2, 3, 4, 5]
    assert response.json()["has_more"] is False


def test_limit_plus_one_returns_the_newest_in_order_and_says_more(
    api, world, conversation, owner_session
):
    add_messages(owner_session, conversation, alternating(6))

    response = page(api, world, conversation, limit=5)

    assert seqs(response) == [2, 3, 4, 5, 6]
    assert response.json()["has_more"] is True


def test_before_seq_pages_back_to_the_start(api, world, conversation, owner_session):
    add_messages(owner_session, conversation, alternating(7))

    first = page(api, world, conversation, limit=3)
    second = page(api, world, conversation, limit=3, before_seq=seqs(first)[0])
    third = page(api, world, conversation, limit=3, before_seq=seqs(second)[0])

    assert (seqs(first), first.json()["has_more"]) == ([5, 6, 7], True)
    assert (seqs(second), second.json()["has_more"]) == ([2, 3, 4], True)
    assert (seqs(third), third.json()["has_more"]) == ([1], False)


def test_before_seq_is_exclusive_and_zero_gives_nothing(api, world, conversation, owner_session):
    add_messages(owner_session, conversation, alternating(3))

    assert seqs(page(api, world, conversation, before_seq=3)) == [1, 2]
    assert page(api, world, conversation, before_seq=0).json() == {"items": [], "has_more": False}
    assert seqs(page(api, world, conversation, before_seq=1000)) == [1, 2, 3]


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


def test_hidden_messages_after_the_last_page_do_not_claim_more(
    api, world, conversation, owner_session
):
    add_messages(
        owner_session,
        conversation,
        [(1, "user", "một"), (2, "assistant", "hai"), (3, "assistant", ""), (4, "tool", "x")],
    )

    response = page(api, world, conversation, limit=2)

    assert (seqs(response), response.json()["has_more"]) == ([1, 2], False)


def test_the_default_page_is_fifty(api, world, conversation, owner_session):
    add_messages(owner_session, conversation, alternating(51))

    response = page(api, world, conversation)

    assert len(seqs(response)) == 50
    assert seqs(response)[0] == 2
    assert response.json()["has_more"] is True


@pytest.mark.parametrize(
    "query",
    ["limit=0", "limit=101", "limit=x", "before_seq=-1", "before_seq=x", f"before_seq={10**30}"],
)
def test_bad_paging_parameters_are_rejected(api, world, conversation, query):
    response = api.browser_of(world.alice).get(
        f"/conversations/{conversation.public_id}/messages?{query}"
    )

    assert response.status_code == 422


def test_the_largest_page_is_accepted(api, world, conversation, owner_session):
    add_messages(owner_session, conversation, alternating(101))

    response = page(api, world, conversation, limit=100)

    assert len(seqs(response)) == 100
    assert response.json()["has_more"] is True


def test_someone_else_cannot_read_any_page(api, world, conversation, owner_session):
    add_messages(owner_session, conversation, alternating(3))
    url = f"/conversations/{conversation.public_id}/messages?limit=1&before_seq=3"

    assert api.browser_of(world.bob).get(url).status_code == 404
    assert api.browser().get(url).status_code == 404


def statements_of(api, world, conversation, **query) -> int:
    seen: list[str] = []

    def record(conn, cursor, statement, parameters, context, executemany):
        seen.append(statement)

    engine = api.core.rc.engine
    event.listen(engine, "before_cursor_execute", record)
    try:
        assert page(api, world, conversation, **query).status_code == 200
    finally:
        event.remove(engine, "before_cursor_execute", record)
    return len(seen)


def test_the_number_of_queries_does_not_depend_on_the_number_of_messages(
    api, world, conversation, owner_session
):
    add_messages(
        owner_session,
        conversation,
        [(seq, "assistant", f"tin {seq} [KB-001#{'a' * 40}]") for seq in range(1, 4)],
    )
    few = statements_of(api, world, conversation)
    add_messages(
        owner_session,
        conversation,
        [(seq, "assistant", f"tin {seq} [KB-001#{'a' * 40}]") for seq in range(4, 45)],
    )
    many = statements_of(api, world, conversation)

    assert many == few
