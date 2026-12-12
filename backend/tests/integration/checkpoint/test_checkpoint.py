"""LangGraph checkpointer through the app role (ADR-016), against the test database."""

import uuid
from typing import Any, TypedDict

import psycopg
import pytest
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from sqlalchemy import Engine, text
from sqlalchemy.exc import ProgrammingError

from helpdesk.agent.checkpoint import open_checkpointer, setup_checkpoint_tables
from helpdesk.core.config import Settings


class _State(TypedDict, total=False):
    topic: str
    answer: str


def _ask(state: _State) -> _State:
    return {"answer": interrupt(f"question about {state.get('topic')}")}


def _build(saver: Any) -> Any:
    builder = StateGraph(_State)
    builder.add_node("ask", _ask)
    builder.add_edge(START, "ask")
    builder.add_edge("ask", END)
    return builder.compile(checkpointer=saver)


@pytest.fixture(scope="module")
def checkpoint_db(settings: Settings, test_database: str) -> str:
    setup_checkpoint_tables(settings, test_database)
    setup_checkpoint_tables(settings, test_database)  # idempotent
    return test_database


def test_interrupt_and_resume_through_the_app_role_with_a_rebuilt_graph(
    settings: Settings, checkpoint_db: str
) -> None:
    config: RunnableConfig = {"configurable": {"thread_id": str(uuid.uuid4())}}
    with open_checkpointer(settings, checkpoint_db) as saver:
        paused = _build(saver).invoke({"topic": "Mật khẩu"}, config)
        assert "__interrupt__" in paused
        assert "Mật khẩu" in paused["__interrupt__"][0].value
    # a new pool and a freshly built graph (as after a process restart) continue the same thread
    with open_checkpointer(settings, checkpoint_db) as saver:
        final = _build(saver).invoke(Command(resume="đã xác minh"), config)
        assert final["answer"] == "đã xác minh"
        assert saver.get_tuple(config) is not None


def test_tables_are_in_lg_and_none_in_public(app_engine: Engine, checkpoint_db: str) -> None:
    with app_engine.connect() as conn:
        rows = conn.execute(
            text("SELECT schemaname, tablename FROM pg_tables WHERE tablename LIKE 'checkpoint%'")
        ).all()
    assert {r[1] for r in rows} >= {"checkpoints", "checkpoint_blobs", "checkpoint_writes"}
    assert {r[0] for r in rows} == {"lg"}


def test_app_role_can_read_and_write_but_not_delete_or_create(
    app_engine: Engine, checkpoint_db: str
) -> None:
    with app_engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM lg.checkpoints")).scalar() is not None
    with pytest.raises(ProgrammingError, match="permission denied"), app_engine.begin() as conn:
        conn.execute(text("DELETE FROM lg.checkpoints"))
    with pytest.raises(ProgrammingError, match="permission denied"), app_engine.begin() as conn:
        conn.execute(text("CREATE TABLE lg.nope (id int)"))


def test_app_role_cannot_run_setup(settings: Settings, checkpoint_db: str) -> None:
    with (
        open_checkpointer(settings, checkpoint_db) as saver,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        saver.setup()


def test_secrets_are_not_in_reprs(settings: Settings, checkpoint_db: str) -> None:
    password = settings.db_app_password.get_secret_value()
    with open_checkpointer(settings, checkpoint_db) as saver:
        assert password not in repr(saver)
        assert password not in repr(saver.conn)
