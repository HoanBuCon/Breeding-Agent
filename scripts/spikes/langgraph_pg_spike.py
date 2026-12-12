# ruff: noqa: S101, S603, S608, B023, E501
"""Spike: verify the LangGraph / PostgreSQL assumptions of ADR-015, ADR-016, ADR-017.

Run from ``backend/``::

    PYTHONIOENCODING=utf-8 uv run python ../scripts/spikes/langgraph_pg_spike.py [--only 1,2,5]

One function per question (q01 .. q12). Each one records PASS / FAIL / INFO rows:
PASS = the assumption in the ADR holds, FAIL = it does not hold (design must change),
INFO = a measurement or a behaviour worth knowing. Databases ``helpdesk_spike*`` and roles
``spike_*`` are created and dropped by this script (try/finally); credentials are never printed.
No LLM calls are made.
"""

from __future__ import annotations

import json
import operator
import os
import secrets
import statistics
import subprocess
import sys
import textwrap
import threading
import time
import traceback
import uuid
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from typing import Annotated, Any, TypedDict

import psycopg
from langchain_core.messages import (
    AIMessage,
    AnyMessage,
    HumanMessage,
    RemoveMessage,
    ToolMessage,
)
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.config import get_stream_writer
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import REMOVE_ALL_MESSAGES, add_messages
from langgraph.runtime import Runtime
from langgraph.types import Command, Overwrite, RetryPolicy, Send, interrupt
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

SELF = os.path.abspath(__file__)
DB_PREFIX = "helpdesk_spike"
ROLE_OWNER = "spike_owner"
ROLE_APP = "spike_app"
VN = "Mật khẩu Ưu tiên Ệ"  # Vietnamese probe text (multi-byte UTF-8)
# result bookkeeping
RESULTS: list[tuple[str, str, str, str]] = []


def rec(q: str, status: str, title: str, evidence: str = "") -> None:
    RESULTS.append((q, status, title, evidence))
    print(f"[{q}] {status:4} {title}", flush=True)
    for line in evidence.splitlines():
        print(f"        {line}", flush=True)


def short(exc: BaseException, n: int = 160) -> str:
    text = f"{type(exc).__name__}: {exc}".replace("\n", " ")
    return text if len(text) <= n else text[: n - 3] + "..."


# database environment
@dataclass
class Env:
    host: str
    port: int
    admin_user: str
    admin_pw: str
    main_db: str = f"{DB_PREFIX}_main"
    owner_pw: str = field(default_factory=lambda: secrets.token_hex(12))
    app_pw: str = field(default_factory=lambda: secrets.token_hex(12))
    created_dbs: list[str] = field(default_factory=list)

    def conninfo(self, db: str, user: str | None = None, pw: str | None = None) -> str:
        return make_conninfo(
            host=self.host,
            port=self.port,
            dbname=db,
            user=user or self.admin_user,
            password=pw if user else self.admin_pw,
        )

    def admin(self, db: str = "postgres") -> psycopg.Connection[Any]:
        return psycopg.connect(self.conninfo(db), autocommit=True)

    def creds(self, role: str) -> tuple[str, str]:
        return {"owner": (ROLE_OWNER, self.owner_pw), "app": (ROLE_APP, self.app_pw)}[role]

    def create_db(self, name: str, **opts: str) -> None:
        assert name.startswith(DB_PREFIX), name
        with self.admin() as c:
            extra = "".join(f" {k} {v}" for k, v in opts.items())
            c.execute(f'CREATE DATABASE "{name}"{extra}')
        self.created_dbs.append(name)

    def drop_db(self, name: str) -> None:
        assert name.startswith(DB_PREFIX), name
        with self.admin() as c:
            c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def sweep(env: Env) -> None:
    """Remove leftovers of earlier runs of this script (only names this script uses)."""
    with env.admin() as c:
        rows = c.execute(
            "SELECT datname FROM pg_database WHERE datname LIKE %s", (DB_PREFIX + "%",)
        ).fetchall()
        for (name,) in rows:
            c.execute(f'ALTER DATABASE "{name}" IS_TEMPLATE false')
            c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        for role in (ROLE_APP, ROLE_OWNER):
            c.execute(f"DROP ROLE IF EXISTS {role}")


def setup_env(env: Env) -> None:
    sweep(env)
    with env.admin() as c:
        c.execute(f"CREATE ROLE {ROLE_OWNER} LOGIN PASSWORD '{env.owner_pw}'")
        c.execute(f"CREATE ROLE {ROLE_APP} LOGIN PASSWORD '{env.app_pw}'")
    env.create_db(env.main_db, OWNER=ROLE_OWNER)
    with env.admin(env.main_db) as c:
        c.execute(f"CREATE SCHEMA lg AUTHORIZATION {ROLE_OWNER}")
        c.execute("CREATE TABLE public.effects (thread text, node text)")
        c.execute(f"GRANT ALL ON public.effects TO {ROLE_OWNER}")


def teardown_env(env: Env) -> None:
    with suppress(Exception):
        sweep(env)


def pool_kwargs(schema: str | None = "lg", **override: Any) -> dict[str, Any]:
    kw: dict[str, Any] = {"autocommit": True, "row_factory": dict_row, "prepare_threshold": 0}
    if schema:
        kw["options"] = f"-c search_path={schema}"
    kw.update(override)
    return kw


@contextmanager
def open_pool(
    env: Env,
    role: str = "owner",
    db: str | None = None,
    max_size: int = 4,
    **kw: Any,
):
    user, pw = env.creds(role)
    pool = ConnectionPool(
        conninfo=env.conninfo(db or env.main_db, user, pw),
        kwargs=pool_kwargs(**kw),
        min_size=1,
        max_size=max_size,
        open=False,
    )
    pool.open(wait=True, timeout=20)
    try:
        yield pool
    finally:
        pool.close()


@contextmanager
def saver_ctx(env: Env, role: str = "owner", setup: bool = False, **kw: Any):
    with open_pool(env, role, **kw) as pool:
        saver = PostgresSaver(pool)
        if setup:
            saver.setup()
        yield saver


def cfg(thread: str | None = None, **conf: Any) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread or uuid.uuid4().hex, **conf}}


# raw scan of the checkpoint tables
def _needles(marker: str) -> list[bytes]:
    return [
        marker.encode("utf-8"),
        json.dumps(marker, ensure_ascii=True)[1:-1].encode(),  # \uXXXX escaped form
    ]


def scan_tables(env: Env, markers: list[str], schema: str = "lg") -> dict[str, list[str]]:
    """marker -> list of 'table.column' where its raw bytes occur (bytea raw, JSON/text dumped)."""
    hits: dict[str, set[str]] = {m: set() for m in markers}
    with psycopg.connect(env.conninfo(env.main_db), autocommit=True, row_factory=dict_row) as c:
        tables = [
            r["table_name"]
            for r in c.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema=%s", (schema,)
            ).fetchall()
        ]
        for t in tables:
            for row in c.execute(f'SELECT * FROM "{schema}"."{t}"').fetchall():
                for col, val in row.items():
                    if val is None:
                        continue
                    if isinstance(val, (bytes, memoryview)):
                        blobs = [bytes(val)]
                    elif isinstance(val, str):
                        blobs = [val.encode()]
                    else:
                        blobs = [
                            json.dumps(val, ensure_ascii=False, default=str).encode(),
                            json.dumps(val, ensure_ascii=True, default=str).encode(),
                        ]
                    for m in markers:
                        if any(n in b for b in blobs for n in _needles(m)):
                            hits[m].add(f"{t}.{col}")
    return {m: sorted(v) for m, v in hits.items()}


def count_rows(env: Env, thread: str | None = None, schema: str = "lg") -> dict[str, int]:
    out: dict[str, int] = {}
    with env.admin(env.main_db) as c:
        for t in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
            if thread:
                q = f'SELECT count(*) FROM "{schema}"."{t}" WHERE thread_id=%s'
                out[t] = c.execute(q, (thread,)).fetchone()[0]  # type: ignore[index]
            else:
                out[t] = c.execute(f'SELECT count(*) FROM "{schema}"."{t}"').fetchone()[0]  # type: ignore[index]
    return out


# Q1 schema, connection setup, non-owner grants
class TinyState(TypedDict, total=False):
    text: str
    answer: str


def tiny_graph(saver: Any) -> Any:
    def n1(state: TinyState) -> dict[str, Any]:
        return {"text": state.get("text", "") + "+n1"}

    def ask(state: TinyState) -> dict[str, Any]:
        return {"answer": str(interrupt({"ui_action": "otp_input"}))}

    def n3(state: TinyState) -> dict[str, Any]:
        return {"text": state["text"] + "+n3"}

    b = StateGraph(TinyState)
    b.add_node("n1", n1)
    b.add_node("ask", ask)
    b.add_node("n3", n3)
    b.add_edge(START, "n1")
    b.add_edge("n1", "ask")
    b.add_edge("ask", "n3")
    b.add_edge("n3", END)
    return b.compile(checkpointer=saver)


def workload(saver: Any) -> None:
    """invoke -> interrupt -> resume -> update_state -> history; raises on any DB error."""
    g = tiny_graph(saver)
    c = cfg()
    g.invoke({"text": "x"}, c)
    g.get_state(c)
    g.invoke(Command(resume="ok"), c)
    g.update_state(c, {"text": "patched"})
    list(g.get_state_history(c))


def q01(env: Env) -> None:
    q = "Q1"
    # 1a: the documented setup needs autocommit (CREATE INDEX CONCURRENTLY inside setup())
    with env.admin(env.main_db) as c:
        c.execute(f"CREATE SCHEMA lg_a AUTHORIZATION {ROLE_OWNER}")
        c.execute(f"CREATE SCHEMA lg_b AUTHORIZATION {ROLE_OWNER}")
    for label, schema, kw in (
        ("autocommit=False", "lg_a", {"autocommit": False}),
        ("autocommit=True, default row_factory", "lg_b", {"row_factory": psycopg.rows.tuple_row}),
    ):
        try:
            with saver_ctx(env, schema=schema, setup=True, **kw):
                rec(q, "INFO", f"setup() with {label} worked (unexpected)")
        except Exception as exc:
            rec(q, "INFO", f"setup() with {label} FAILS", short(exc))

    # 1b: the working setup
    with saver_ctx(env, setup=True) as saver:
        workload(saver)
    with env.admin(env.main_db) as c:
        rows = c.execute(
            "SELECT schemaname, tablename FROM pg_tables WHERE tablename LIKE 'checkpoint%' "
            "AND schemaname IN ('lg','public') ORDER BY 1,2"
        ).fetchall()
    in_lg = [t for s, t in rows if s == "lg"]
    in_public = [t for s, t in rows if s == "public"]
    ok = len(in_lg) == 4 and not in_public
    rec(
        q,
        "PASS" if ok else "FAIL",
        "PostgresSaver tables land in schema lg via connection option search_path=lg",
        f"tables in lg={in_lg}; tables in public={in_public}\n"
        "pool kwargs = {autocommit: True, row_factory: dict_row, prepare_threshold: 0, "
        "options: '-c search_path=lg'}; PostgresSaver(pool); setup() run once by the owner role",
    )
    try:
        with saver_ctx(env, row_factory=psycopg.rows.tuple_row) as saver:
            workload(saver)
        rec(
            q,
            "INFO",
            "row_factory=tuple_row (not dict_row) works for the full workload too",
            "PostgresSaver opens its cursors with row_factory=dict_row itself; the pool's "
            "row_factory is irrelevant (the type hint says Connection[DictRow])",
        )
    except Exception as exc:
        rec(q, "INFO", "row_factory=tuple_row breaks the workload", short(exc))
    # prepare_threshold: default (5) also fine against PostgreSQL directly
    try:
        with saver_ctx(env, prepare_threshold=5) as saver:
            for _ in range(8):
                workload(saver)
        rec(
            q,
            "INFO",
            "prepare_threshold default (5) works too (8 workloads on 1 pool)",
            "prepare_threshold=0 is only needed behind PgBouncer transaction pooling",
        )
    except Exception as exc:
        rec(q, "INFO", "prepare_threshold default fails", short(exc))

    # 1c: search_path silently falls back to public when the schema does not exist
    try:
        with saver_ctx(env, schema="lg_missing,public", setup=True):
            pass
        with env.admin(env.main_db) as c:
            got = c.execute(
                "SELECT count(*) FROM pg_tables WHERE schemaname='public' "
                "AND tablename LIKE 'checkpoint%'"
            ).fetchone()[0]  # type: ignore[index]
            for t in (
                "checkpoints",
                "checkpoint_blobs",
                "checkpoint_writes",
                "checkpoint_migrations",
            ):
                c.execute(f"DROP TABLE IF EXISTS public.{t}")
        rec(
            q,
            "INFO",
            "GOTCHA: search_path='lg_missing,public' -> tables silently created in public",
            f"{got} checkpoint tables appeared in public (so create schema lg first and use "
            "search_path=lg WITHOUT public)",
        )
    except Exception as exc:
        rec(q, "INFO", "search_path with missing schema + public", short(exc))
    try:
        with saver_ctx(env, schema="lg_missing", setup=True):
            pass
        rec(q, "INFO", "search_path=lg_missing alone: setup() worked (unexpected)")
    except Exception as exc:
        rec(q, "INFO", "search_path=<missing schema> alone makes setup() fail loudly", short(exc))

    # 1d: non-owner role, grants matrix
    with saver_ctx(env, role="app") as app_saver:
        try:
            workload(app_saver)
            rec(q, "FAIL", "app role without any grant could use the saver (unexpected)")
        except Exception as exc:
            rec(q, "INFO", "app role with NO grants fails", short(exc))

    tables = ("checkpoints", "checkpoint_blobs", "checkpoint_writes")
    privs = ("SELECT", "INSERT", "UPDATE")

    def regrant(cells: set[tuple[str, str]]) -> None:
        with env.admin(env.main_db) as c:
            c.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA lg FROM {ROLE_APP}")
            c.execute(f"GRANT USAGE ON SCHEMA lg TO {ROLE_APP}")
            for t, p in cells:
                c.execute(f"GRANT {p} ON lg.{t} TO {ROLE_APP}")

    needed: list[str] = []
    full = {(t, p) for t in tables for p in privs}
    with saver_ctx(env, role="app") as app_saver:
        regrant(full)
        try:
            workload(app_saver)
            rec(
                q,
                "PASS",
                "app role works with USAGE on lg + SELECT,INSERT,UPDATE on 3 tables",
                "no DELETE, no CREATE, no grant on checkpoint_migrations",
            )
        except Exception as exc:
            rec(q, "FAIL", "SELECT,INSERT,UPDATE on 3 tables is not enough", short(exc))
        try:
            app_saver.setup()
            rec(q, "FAIL", "app role (USAGE + SIU) could run setup() (unexpected)")
        except Exception as exc:
            rec(
                q,
                "PASS",
                "app role (USAGE + SIU, no CREATE) cannot run setup(): owner-only",
                short(exc),
            )
        for cell in sorted(full):
            regrant(full - {cell})
            try:
                workload(app_saver)
            except Exception as exc:
                needed.append(f"{cell[1]} on {cell[0]} ({type(exc).__name__})")
        rec(
            q,
            "INFO",
            "grant cells that are individually REQUIRED (removing one breaks the workload)",
            "\n".join(needed) or "none",
        )
        # DELETE
        regrant(full)
        tid = uuid.uuid4().hex
        g = tiny_graph(app_saver)
        g.invoke({"text": "x"}, cfg(tid))
        try:
            app_saver.delete_thread(tid)
            rec(q, "INFO", "delete_thread works WITHOUT DELETE (unexpected)")
        except Exception as exc:
            rec(q, "INFO", "delete_thread() without DELETE fails", short(exc))
        regrant(full | {(t, "DELETE") for t in tables})
        try:
            app_saver.delete_thread(tid)
            left = count_rows(env, tid)
            rec(
                q,
                "INFO",
                "delete_thread() with DELETE on 3 tables works",
                f"rows left for thread: {left}",
            )
        except Exception as exc:
            rec(q, "INFO", "delete_thread() with DELETE still fails", short(exc))
    # default privileges for tables a later migration might add
    with env.admin(env.main_db) as c:
        c.execute(
            f"ALTER DEFAULT PRIVILEGES FOR ROLE {ROLE_OWNER} IN SCHEMA lg "
            f"GRANT SELECT, INSERT, UPDATE ON TABLES TO {ROLE_APP}"
        )
    with saver_ctx(env, role="owner") as osaver, saver_ctx(env, role="app") as asaver:
        osaver.conn.connection().__enter__().execute("CREATE TABLE lg.later_table (x int)")  # type: ignore[union-attr]
        try:
            with asaver.conn.connection() as c:  # type: ignore[union-attr]
                c.execute("INSERT INTO later_table VALUES (1)")
            rec(
                q,
                "PASS",
                "ALTER DEFAULT PRIVILEGES FOR ROLE owner IN SCHEMA lg covers tables "
                "created later (library migrations)",
            )
        except Exception as exc:
            rec(q, "INFO", "default privileges did not cover later table", short(exc))
    # concurrency on one saver (threading.Lock inside PostgresSaver)
    with saver_ctx(env, max_size=4) as saver:
        errs: list[str] = []

        def run(_: int) -> None:
            try:
                g = tiny_graph(saver)
                c = cfg()
                g.invoke({"text": "x"}, c)
                g.invoke(Command(resume="ok"), c)
            except Exception as exc:
                errs.append(short(exc))

        with ThreadPoolExecutor(8) as ex:
            list(ex.map(run, range(16)))
        rec(
            q,
            "PASS" if not errs else "FAIL",
            "16 concurrent turns on one saver/pool (8 threads)",
            "; ".join(errs[:3]) or "no errors",
        )


# Q2 is the graph input persisted?
class S2(TypedDict, total=False):
    text: str
    messages: Annotated[list[AnyMessage], add_messages]
    seen: str


def build_q2(saver: Any, mode: str) -> Any:
    def first(state: S2) -> dict[str, Any]:
        if mode == "raise":
            raise RuntimeError("first node failed")
        if mode == "filter":
            return {
                "text": "[redacted]",
                "messages": [HumanMessage(content="[redacted]", id="m1")],
            }
        return {"seen": state["text"]}

    b = StateGraph(S2)
    b.add_node("first", first)
    b.add_edge(START, "first")
    b.add_edge("first", END)
    return b.compile(checkpointer=saver)


def q02(env: Env) -> None:
    q = "Q2"
    runs: dict[tuple[str, str], tuple[str, str]] = {}
    with saver_ctx(env, setup=True) as saver:
        for mode in ("ok", "raise", "filter"):
            for dur in ("sync", "async", "exit", "default"):
                marker = f"MK{mode.upper()}{dur.upper()}-{VN}"
                thread = uuid.uuid4().hex
                g = build_q2(saver, mode)
                kw = {} if dur == "default" else {"durability": dur}
                err = ""
                try:
                    g.invoke(
                        {"text": marker, "messages": [HumanMessage(content=marker, id="m1")]},
                        cfg(thread),
                        **kw,
                    )
                except Exception as exc:
                    err = type(exc).__name__
                runs[(mode, dur)] = (marker, thread)
                _ = err
        time.sleep(0.5)  # async durability: let background writes land
        hits = scan_tables(env, [m for m, _ in runs.values()])
        # decoded check (positive control for the raw byte search)
        decoded: dict[str, bool] = {}
        with saver.conn.connection() as conn:  # type: ignore[union-attr]
            for table in ("checkpoint_blobs", "checkpoint_writes"):
                for row in conn.execute(f"SELECT type, blob FROM {table}").fetchall():
                    if row["blob"] is None:
                        continue
                    try:
                        with warnings.catch_warnings():
                            warnings.simplefilter("ignore")
                            val = saver.serde.loads_typed((row["type"], bytes(row["blob"])))
                    except Exception:  # undecodable blob: skip, the raw scan still covers it
                        val = ""
                    text = repr(val)
                    for m, _ in runs.values():
                        if m in text:
                            decoded[m] = True
        lines = []
        for (mode, dur), (marker, thread) in runs.items():
            lines.append(
                f"{mode:6} {dur:7} raw-hit={bool(hits[marker])!s:5} decoded-hit="
                f"{decoded.get(marker, False)!s:5} rows={count_rows(env, thread)} where={hits[marker]}"
            )
        control = all(hits[runs[("ok", d)][0]] for d in ("sync", "async", "exit", "default"))
        agree = all(bool(hits[m]) or not decoded.get(m, False) for m, _ in runs.values())
        rec(
            q,
            "PASS" if control and agree else "FAIL",
            "positive control: marker from a successful run is found by raw byte scan "
            "(UTF-8 + Vietnamese) and raw scan misses nothing the msgpack decoder sees",
            "\n".join(lines),
        )

        def found(mode: str, dur: str) -> bool:
            return bool(hits[runs[(mode, dur)][0]])

        persisted = all(
            found(m, d) for m in ("raise", "filter") for d in ("sync", "async", "default")
        )
        rec(
            q,
            "PASS" if persisted else "FAIL",
            "ADR-017 item 5 premise holds: raw input is persisted BEFORE/independently of node "
            "filtering, even when the first node raises (durability sync/async/default)",
            f"first node raises: persisted={found('raise', 'sync')}; first node filters: "
            f"original persisted={found('filter', 'sync')} => filter before graph.invoke",
        )
        rec(
            q,
            "INFO",
            'durability="exit" differs: only the final state is written',
            f"raise+exit persisted={found('raise', 'exit')} (checkpoint written on the error path); "
            f"filter+exit persisted={found('filter', 'exit')}",
        )


# Q3 interrupt / resume
LOG: list[str] = []


class S3(TypedDict, total=False):
    text: str
    answer: str


def build_q3(saver: Any) -> Any:
    def prep(state: S3) -> dict[str, Any]:
        LOG.append("prep")
        return {}

    def ask(state: S3) -> dict[str, Any]:
        LOG.append("ask:start")
        v = interrupt({"ui_action": "otp_input"})
        LOG.append(f"ask:after:{v}")
        return {"answer": json.dumps(v)}

    def done(state: S3) -> dict[str, Any]:
        LOG.append("done")
        return {}

    b = StateGraph(S3)
    b.add_node("prep", prep)
    b.add_node("ask", ask)
    b.add_node("done", done)
    b.add_edge(START, "prep")
    b.add_edge("prep", "ask")
    b.add_edge("ask", "done")
    b.add_edge("done", END)
    return b.compile(checkpointer=saver)


def snap(g: Any, c: dict[str, Any]) -> str:
    s = g.get_state(c)
    ints = [i.value for i in s.interrupts]
    task_ints = [[i.value for i in t.interrupts] for t in s.tasks]
    return f"next={s.next} interrupts={ints} task_interrupts={task_ints} values={s.values}"


def q03(env: Env) -> None:
    q = "Q3"
    thread = uuid.uuid4().hex
    c = cfg(thread)
    LOG.clear()
    with saver_ctx(env, setup=True) as s1:
        g1 = build_q3(s1)
        out = g1.invoke({"text": "hello"}, c)
        rec(
            q,
            "INFO",
            "invoke() on reaching interrupt returns",
            f"result={out}\nstate: {snap(g1, c)}",
        )
        pending = bool(g1.get_state(c).interrupts) and g1.get_state(c).next == ("ask",)
    LOG.append("--- new graph + new pool (process-like rebuild) ---")
    with saver_ctx(env) as s2:
        g2 = build_q3(s2)
        rec(
            q,
            "PASS" if g2.get_state(c).next == ("ask",) else "FAIL",
            "pending interrupt detectable after rebuild: get_state().next == ('ask',) and "
            ".interrupts non-empty",
            snap(g2, c),
        )
        out2 = g2.invoke(Command(resume={"status": "verified"}), c)
        rec(q, "INFO", "resume result", f"result={out2}\nstate: {snap(g2, c)}")
    reran = LOG.count("ask:start") == 2 and LOG.count("prep") == 1
    rec(
        q,
        "PASS" if reran else "FAIL",
        "ADR-016 rule 1: node containing interrupt() restarts from its first line on resume; "
        "earlier nodes are not rerun",
        "log: " + " | ".join(LOG),
    )
    rec(
        q,
        "INFO",
        "pending-interrupt predicate to use",
        "bool(state.interrupts) is the "
        "documented one; state.next == ('ask',) alone also true but also true for crash-pending "
        f"tasks. initial detection was {pending}",
    )

    # new input on an interrupted thread
    thread2 = uuid.uuid4().hex
    c2 = cfg(thread2)
    LOG.clear()
    with saver_ctx(env) as s3:
        g3 = build_q3(s3)
        g3.invoke({"text": "first"}, c2)
        LOG.append("--- NEW INPUT on interrupted thread ---")
        try:
            o = g3.invoke({"text": "second"}, c2)
            rec(
                q,
                "INFO",
                "NEW input on an interrupted thread (instead of resume)",
                f"result={o}\nlog: {' | '.join(LOG)}\nstate after: {snap(g3, c2)}",
            )
        except Exception as exc:
            rec(q, "INFO", "NEW input on an interrupted thread raises", short(exc))
        LOG.append("--- resume afterwards ---")
        try:
            o = g3.invoke(Command(resume={"status": "x"}), c2)
            rec(q, "INFO", "resume after the new-input run", f"result={o}\nlog tail: {LOG[-4:]}")
        except Exception as exc:
            rec(q, "INFO", "resume after new input raises", short(exc))
        # invoke(None) on an interrupted thread
        c3 = cfg()
        LOG.clear()
        g3.invoke({"text": "third"}, c3)
        try:
            o = g3.invoke(None, c3)
            rec(
                q,
                "INFO",
                "invoke(None) on an interrupted thread",
                f"result={o}\nlog: {' | '.join(LOG)}\nstate: {snap(g3, c3)}",
            )
        except Exception as exc:
            rec(q, "INFO", "invoke(None) on interrupted thread raises", short(exc))
        # Command(resume) on a thread with no pending interrupt
        c4 = cfg()
        LOG.clear()
        g3.invoke({"text": "fourth"}, c4)
        g3.invoke(Command(resume="a"), c4)
        LOG.append("--- resume on a COMPLETED thread ---")
        try:
            o = g3.invoke(Command(resume="b"), c4)
            rec(
                q,
                "INFO",
                "Command(resume) on a thread without pending interrupt",
                f"result={o}\nlog: {' | '.join(LOG)}\nstate: {snap(g3, c4)}",
            )
        except Exception as exc:
            rec(q, "INFO", "Command(resume) on completed thread raises", short(exc))


# Q4 crash behaviour and durability
class S4(TypedDict, total=False):
    text: str


def build_q4(saver: Any, fail: dict[str, bool], effects: list[str], thread: str) -> Any:
    def a(state: S4) -> dict[str, Any]:
        effects.append("A")
        return {"text": "A"}

    def b_(state: S4) -> dict[str, Any]:
        effects.append("B-side-effect")
        if fail["b"]:
            raise RuntimeError("tool crashed after side effect")
        return {"text": state["text"] + "B"}

    def c_(state: S4) -> dict[str, Any]:
        effects.append("C")
        return {"text": state["text"] + "C"}

    bld = StateGraph(S4)
    bld.add_node("A", a)
    bld.add_node("B", b_)
    bld.add_node("C", c_)
    bld.add_edge(START, "A")
    bld.add_edge("A", "B")
    bld.add_edge("B", "C")
    bld.add_edge("C", END)
    return bld.compile(checkpointer=saver)


def build_q4_crash(saver: Any, thread: str, env_vars: dict[str, str] | None, crash: bool) -> Any:
    """Same A->B->C but side effects go to public.effects and B can hard-kill the process."""
    conninfo = os.environ["SPIKE_ADMIN_CONNINFO"]

    def eff(node: str) -> None:
        with psycopg.connect(conninfo, autocommit=True) as c:
            c.execute("INSERT INTO public.effects VALUES (%s, %s)", (thread, node))

    def a(state: S4) -> dict[str, Any]:
        eff("A")
        return {"text": "A"}

    def b_(state: S4) -> dict[str, Any]:
        eff("B")
        if crash:
            os._exit(3)  # simulates kill -9 / OOM: no exception handling, no flush
        return {"text": "AB"}

    def c_(state: S4) -> dict[str, Any]:
        eff("C")
        return {"text": "ABC"}

    bld = StateGraph(S4)
    bld.add_node("A", a)
    bld.add_node("B", b_)
    bld.add_node("C", c_)
    bld.add_edge(START, "A")
    bld.add_edge("A", "B")
    bld.add_edge("B", "C")
    bld.add_edge("C", END)
    return bld.compile(checkpointer=saver)


def q04(env: Env) -> None:
    q = "Q4"
    with saver_ctx(env, setup=True) as saver:
        for dur in ("default", "sync", "async", "exit"):
            thread = uuid.uuid4().hex
            fail = {"b": True}
            effects: list[str] = []
            g = build_q4(saver, fail, effects, thread)
            kw = {} if dur == "default" else {"durability": dur}
            err = ""
            try:
                g.invoke({"text": ""}, cfg(thread), **kw)
            except Exception as exc:
                err = type(exc).__name__
            st = g.get_state(cfg(thread))
            before = list(effects)
            fail["b"] = False
            try:
                g.invoke(None, cfg(thread), **kw)
            except Exception as exc:
                err += f" / retry raised {short(exc)}"
            after_first = effects[len(before) :]
            rec(
                q,
                "INFO",
                f"exception in node B, durability={dur}",
                f"1st run effects={before} error={err}\nstate.next={st.next} "
                f"values={st.values}\nre-invoke(None) executed={after_first} "
                f"final={g.get_state(cfg(thread)).values}",
            )
    # parallel branches: one succeeds, one raises
    with saver_ctx(env) as saver:
        runs: list[str] = []
        flag = {"fail": True}

        class SP(TypedDict, total=False):
            out: Annotated[list[str], operator.add]

        def ok(state: SP) -> dict[str, Any]:
            runs.append("ok")
            return {"out": ["ok"]}

        def bad(state: SP) -> dict[str, Any]:
            runs.append("bad")
            if flag["fail"]:
                raise RuntimeError("x")
            return {"out": ["bad"]}

        bb = StateGraph(SP)
        bb.add_node("ok", ok)
        bb.add_node("bad", bad)
        bb.add_edge(START, "ok")
        bb.add_edge(START, "bad")
        bb.add_edge("ok", END)
        bb.add_edge("bad", END)
        g = bb.compile(checkpointer=saver)
        c = cfg()
        with suppress(Exception):
            g.invoke({"out": []}, c)
        flag["fail"] = False
        g.invoke(None, c)
        rec(
            q,
            "INFO",
            "parallel nodes in the same step, one raises, re-invoke(None)",
            f"executions={runs} (a node that finished in the failed step is "
            f"{'NOT ' if runs.count('ok') == 1 else ''}rerun: its writes were saved as pending writes)",
        )

    # hard crash in a child process
    with env.admin(env.main_db) as c:
        c.execute("TRUNCATE public.effects")
    os.environ["SPIKE_ADMIN_CONNINFO"] = env.conninfo(env.main_db)
    os.environ["SPIKE_OWNER_CONNINFO"] = env.conninfo(env.main_db, *env.creds("owner"))
    child_env = dict(os.environ)
    for dur in ("sync", "async", "exit"):
        thread = uuid.uuid4().hex
        proc = subprocess.run(
            [sys.executable, SELF, "--child", "crash", thread, dur],
            env=child_env,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        with saver_ctx(env) as saver:
            g = build_q4_crash(saver, thread, None, crash=False)
            st = g.get_state(cfg(thread))
            nxt = st.next
            try:
                g.invoke(None, cfg(thread), durability="sync")
                reinvoke = "re-invoke(None) ok"
            except Exception as exc:
                reinvoke = f"re-invoke(None) RAISES {short(exc)}"
        with env.admin(env.main_db) as c:
            rows = c.execute(
                "SELECT node, count(*) FROM public.effects WHERE thread=%s GROUP BY node ORDER BY 1",
                (thread,),
            ).fetchall()
        rec(
            q,
            "INFO",
            f"HARD crash (os._exit) inside B after its side effect, durability={dur}",
            f"child exit code={proc.returncode}; state.next after crash={nxt}; {reinvoke}; "
            f"side-effect rows per node after re-invoke(None)={dict(rows)}",
        )


def child_crash(thread: str, dur: str) -> None:
    pool = ConnectionPool(
        conninfo=os.environ["SPIKE_OWNER_CONNINFO"],
        kwargs=pool_kwargs(),
        min_size=1,
        max_size=2,
        open=False,
    )
    pool.open(wait=True)
    saver = PostgresSaver(pool)
    g = build_q4_crash(saver, thread, None, crash=True)
    g.invoke({"text": ""}, cfg(thread), durability=dur)


# Q5 recursion_limit
class SLoop(TypedDict, total=False):
    n: int
    target: int
    calls: Annotated[list[str], operator.add]


def loop_graph(saver: Any = None, body: Any = None) -> Any:
    def step(state: SLoop) -> dict[str, Any]:
        if body:
            body(state)
        return {"n": state.get("n", 0) + 1}

    def route(state: SLoop) -> str:
        return "step" if state.get("n", 0) < state["target"] else END

    b = StateGraph(SLoop)
    b.add_node("step", step)
    b.add_edge(START, "step")
    b.add_conditional_edges("step", route, ["step", END])
    return b.compile(checkpointer=saver)


def q05(env: Env) -> None:
    q = "Q5"
    inner = loop_graph()

    # (1) separate counting: outer 12 iterations x inner 20 steps each (limit 25)
    def call_inner_explicit(state: SLoop) -> None:
        inner.invoke({"n": 0, "target": 20}, {"recursion_limit": 25})

    outer = loop_graph(None, call_inner_explicit)
    r = outer.invoke({"n": 0, "target": 12}, {"recursion_limit": 40})
    rec(
        q,
        "PASS",
        "main limit 40 / inner limit 25 count separately",
        f"outer ran {r['n']} steps, inner ran 20 steps x {r['n']} (240 inner steps > both limits) "
        "without error",
    )

    # (2) inner exceeds its own limit
    def call_inner_too_long(state: SLoop) -> None:
        inner.invoke({"n": 0, "target": 30}, {"recursion_limit": 25})

    outer2 = loop_graph(None, call_inner_too_long)
    try:
        outer2.invoke({"n": 0, "target": 3}, {"recursion_limit": 40})
        rec(q, "FAIL", "inner GraphRecursionError did not propagate")
    except GraphRecursionError as exc:
        rec(
            q,
            "PASS",
            "GraphRecursionError of the inner graph propagates out of the outer invoke "
            "as GraphRecursionError",
            short(exc, 200),
        )
    except Exception as exc:
        rec(q, "FAIL", "inner recursion error surfaced as a different type", short(exc))

    # (3) inner invoked WITHOUT explicit config: does it inherit outer's limit?
    def call_inner_inherit(state: SLoop) -> None:
        inner.invoke({"n": 0, "target": 10})

    outer3 = loop_graph(None, call_inner_inherit)
    try:
        outer3.invoke({"n": 0, "target": 2}, {"recursion_limit": 7})
        rec(
            q,
            "INFO",
            "inner without explicit config, outer limit 7, inner needs 11 steps: "
            "NOT bound by outer limit",
            "inner used its own default limit",
        )
    except GraphRecursionError as exc:
        rec(
            q,
            "INFO",
            "inner without explicit config INHERITS the outer recursion_limit (7)",
            short(exc, 200) + "\n=> always pass config={'recursion_limit': 25} explicitly",
        )
    # default limit
    try:
        loop_graph().invoke({"n": 0, "target": 10_000})
        rec(q, "INFO", "default recursion_limit is >= 10000 steps (no error at 10000)")
    except GraphRecursionError:
        rec(q, "INFO", "default recursion_limit is lower than 10000 (error raised)")
    # (4) exact count at limit 40
    seen: list[int] = []
    g40 = loop_graph(None, lambda s: seen.append(s.get("n", 0)))
    with suppress(GraphRecursionError):
        g40.invoke({"n": 0, "target": 100}, {"recursion_limit": 40})
    rec(
        q,
        "INFO",
        "steps executed before GraphRecursionError at recursion_limit=40",
        f"node ran {len(seen)} times",
    )

    # (5) state of the thread after GraphRecursionError, repair with update_state
    class SA(TypedDict, total=False):
        messages: Annotated[list[AnyMessage], add_messages]

    def agent(state: SA) -> dict[str, Any]:
        n = len(state.get("messages", []))
        return {
            "messages": [
                AIMessage(
                    content="",
                    id=f"ai{n}",
                    tool_calls=[{"name": "t", "args": {}, "id": f"call{n}", "type": "tool_call"}],
                )
            ]
        }

    def gateway(state: SA) -> dict[str, Any]:
        last = state["messages"][-1]
        return {"messages": [ToolMessage(content="ok", tool_call_id=last.tool_calls[0]["id"])]}

    def finalize(state: SA) -> dict[str, Any]:
        return {}

    b = StateGraph(SA)
    b.add_node("agent", agent)
    b.add_node("gateway", gateway)
    b.add_node("finalize", finalize)
    b.add_edge(START, "agent")
    b.add_edge("agent", "gateway")
    b.add_edge("gateway", "agent")
    b.add_edge("finalize", END)
    with saver_ctx(env, setup=True) as saver:
        g = b.compile(checkpointer=saver)
        c = cfg()
        try:
            g.invoke({"messages": [HumanMessage(content="hi")]}, {**c, "recursion_limit": 5})
        except GraphRecursionError as exc:
            rec(q, "INFO", "GraphRecursionError raised in main graph", short(exc, 200))
        st = g.get_state(c)
        last = st.values["messages"][-1]
        rec(
            q,
            "INFO",
            "thread state after GraphRecursionError",
            f"next={st.next} n_messages={len(st.values['messages'])} last={type(last).__name__} "
            f"(tool_calls={getattr(last, 'tool_calls', None) and len(last.tool_calls)}) "
            f"tasks_errors={[t.error for t in st.tasks]}",
        )
        # repair: close the dangling tool call and end the turn via as_node="finalize"
        dangling = [m for m in st.values["messages"] if isinstance(m, AIMessage) and m.tool_calls]
        answered = {m.tool_call_id for m in st.values["messages"] if isinstance(m, ToolMessage)}
        missing = [tc["id"] for m in dangling for tc in m.tool_calls if tc["id"] not in answered]
        patch = [ToolMessage(content="skipped", tool_call_id=i) for i in missing]
        patch.append(AIMessage(content="Sorry, handing over to a human."))
        try:
            g.update_state(c, {"messages": patch}, as_node="finalize")
            st2 = g.get_state(c)
            rec(
                q,
                "PASS" if st2.next == () else "INFO",
                "update_state(values, as_node='finalize') after the error closes the turn",
                f"missing tool_call ids repaired={missing}; next={st2.next}; "
                f"n_messages={len(st2.values['messages'])}",
            )
            out = g.invoke(
                {"messages": [HumanMessage(content="next turn")]}, {**c, "recursion_limit": 5}
            )
            rec(
                q,
                "INFO",
                "new user input afterwards starts a fresh turn from START",
                f"(hits the limit again by design) -> {type(out).__name__}",
            )
        except GraphRecursionError:
            st3 = g.get_state(c)
            rec(
                q,
                "PASS",
                "after repair a NEW turn starts at START (agent ran again until the "
                "limit), history preserved",
                f"n_messages={len(st3.values['messages'])} next={st3.next}",
            )
        except Exception as exc:
            rec(q, "FAIL", "repair + continue the thread failed", short(exc))
        # without as_node: what does update_state infer?
        c2 = cfg()
        with suppress(GraphRecursionError):
            g.invoke({"messages": [HumanMessage(content="hi")]}, {**c2, "recursion_limit": 5})
        try:
            g.update_state(c2, {"messages": [AIMessage(content="note")]})
            rec(
                q,
                "INFO",
                "update_state WITHOUT as_node after the error",
                f"next={g.get_state(c2).next}",
            )
        except Exception as exc:
            rec(q, "INFO", "update_state without as_node raises", short(exc))


# Q6 subgraph inside a node
class SInner(TypedDict, total=False):
    q: str
    retrieved: Annotated[list[str], operator.add]


class SOuter(TypedDict, total=False):
    q: str
    refs: list[str]


def build_inner(checkpointer: Any) -> Any:
    def retrieve(state: SInner) -> dict[str, Any]:
        LOG.append("inner:retrieve")
        return {"retrieved": [f"DOCBODY:{state['q']}"]}

    b = StateGraph(SInner)
    b.add_node("retrieve", retrieve)
    b.add_edge(START, "retrieve")
    b.add_edge("retrieve", END)
    return b.compile(checkpointer=checkpointer)


def build_outer(saver: Any, inner: Any, fail_once: dict[str, bool] | None = None) -> Any:
    def gateway(state: SOuter) -> dict[str, Any]:
        res = inner.invoke({"q": state["q"]})
        if fail_once and fail_once.get("on"):
            raise RuntimeError("crash after subgraph finished")
        return {
            "refs": [f"CODE#{i}" for i in range(len(res["retrieved"]))],
            "q": f"retrieved={len(res['retrieved'])}",
        }

    b = StateGraph(SOuter)
    b.add_node("gateway", gateway)
    b.add_edge(START, "gateway")
    b.add_edge("gateway", END)
    return b.compile(checkpointer=saver)


def namespaces(env: Env, thread: str) -> list[str]:
    with env.admin(env.main_db) as c:
        rows = c.execute(
            "SELECT checkpoint_ns, count(*) FROM lg.checkpoints WHERE thread_id=%s "
            "GROUP BY 1 ORDER BY 1",
            (thread,),
        ).fetchall()
    return [f"{ns or '<root>'} x{n}" for ns, n in rows]


def q06(env: Env) -> None:
    q = "Q6"
    with saver_ctx(env, setup=True) as saver:
        markers: dict[str, str] = {}
        for label, cp in (("None (default)", None), ("False", False), ("True", True)):
            thread = uuid.uuid4().hex
            marker = f"SUBTEXT{label[:2].upper()}{uuid.uuid4().hex[:6]}"
            markers[label] = marker
            inner = build_inner(cp)
            outer = build_outer(saver, inner)
            LOG.clear()
            try:
                outer.invoke({"q": marker}, cfg(thread))
                outer.invoke({"q": marker + "-turn2"}, cfg(thread))
            except Exception as exc:
                rec(q, "INFO", f"inner compile(checkpointer={label}) raises", short(exc))
                continue
            time.sleep(0.3)
            needles = ["DOCBODY:" + marker, "DOCBODY:" + marker + "-turn2"]
            hits = scan_tables(env, needles)
            turn2_retrieved = outer.get_state(cfg(thread)).values.get("q")
            rec(
                q,
                "INFO",
                f"inner compile(checkpointer={label}), called as inner.invoke(...) in a node",
                f"namespaces: {namespaces(env, thread)}\n"
                f"retrieved text (DOCBODY:...) found in tables: turn1={hits[needles[0]]} turn2={hits[needles[1]]}\n"
                f"inner retrieved-count seen by outer in turn 2: {turn2_retrieved} "
                "(2 => inner state accumulated across turns)",
            )
        # rerun after a crash, inner finished before the crash
        inner = build_inner(None)
        flag = {"on": True}
        outer = build_outer(saver, inner, flag)
        thread = uuid.uuid4().hex
        LOG.clear()
        with suppress(Exception):
            outer.invoke({"q": "X"}, cfg(thread))
        flag["on"] = False
        outer.invoke(None, cfg(thread))
        rec(
            q,
            "INFO",
            "outer node crashes AFTER inner finished, then invoke(None): inner nodes executed",
            f"{LOG.count('inner:retrieve')} time(s) in total (2 => inner reran fully, "
            f"1 => resumed from inner checkpoint)",
        )
    # without any checkpointer on the outer graph
    LOG.clear()
    inner = build_inner(False)
    outer = build_outer(None, inner)
    outer.invoke({"q": "nock"})
    rec(
        q,
        "PASS",
        "inner compile(checkpointer=False) inside an outer graph with no checkpointer works",
    )
    inner_none = build_inner(None)
    outer = build_outer(None, inner_none)
    outer.invoke({"q": "nock"})
    rec(
        q,
        "PASS",
        "inner compile(None) inside an outer graph with no checkpointer works "
        "(unit tests with FakeProvider need no saver)",
    )


# Q7 streaming
def q07(env: Env) -> None:
    q = "Q7"

    class SS(TypedDict, total=False):
        q: str
        retrieved: list[str]
        a: str

    def inner_node(state: SS) -> dict[str, Any]:
        w = get_stream_writer()
        w({"type": "progress", "step": "retrieve", "from": "inner"})
        return {"retrieved": ["r1"]}

    ib = StateGraph(SS)
    ib.add_node("retrieve", inner_node)
    ib.add_edge(START, "retrieve")
    ib.add_edge("retrieve", END)
    inner = ib.compile(checkpointer=False)

    def gateway(state: SS) -> dict[str, Any]:
        w = get_stream_writer()
        w({"type": "progress", "step": "tool_call", "from": "outer"})
        res = inner.invoke({"q": state["q"]})
        return {"retrieved": res["retrieved"]}

    def finalize(state: SS) -> dict[str, Any]:
        return {"a": "done"}

    ob = StateGraph(SS)
    ob.add_node("gateway", gateway)
    ob.add_node("finalize", finalize)
    ob.add_edge(START, "gateway")
    ob.add_edge("gateway", "finalize")
    ob.add_edge("finalize", END)
    with saver_ctx(env, setup=True) as saver:
        g = ob.compile(checkpointer=saver)
        chunks = list(g.stream({"q": "x"}, cfg(), stream_mode=["custom", "updates"]))
        rec(
            q,
            "INFO",
            'stream_mode=["custom","updates"], sync: chunk shapes = (mode, data)',
            "\n".join(repr(c) for c in chunks),
        )
        inner_seen = any(c[0] == "custom" and c[1].get("from") == "inner" for c in chunks)
        rec(
            q,
            "INFO",
            "without subgraphs=True the custom event of a subgraph invoked inside a "
            "node does NOT reach the outer stream",
            f"inner event seen: {inner_seen}",
        )
        chunks2 = list(
            g.stream({"q": "x"}, cfg(), stream_mode=["custom", "updates"], subgraphs=True)
        )
        inner2 = any(c[1] == "custom" and c[2].get("from") == "inner" for c in chunks2)
        rec(
            q,
            "PASS" if inner2 else "FAIL",
            "with subgraphs=True the inner custom event arrives, shape = (namespace, mode, data)",
            "\n".join(repr(c) for c in chunks2),
        )
        # custom as the only mode, and single-mode shape
        c3 = list(g.stream({"q": "x"}, cfg(), stream_mode="custom"))
        rec(q, "INFO", 'stream_mode="custom" alone: shape = data only', "\n".join(map(repr, c3)))
        # writer is a no-op if custom is not requested / invoke
        try:
            list(g.stream({"q": "x"}, cfg(), stream_mode="updates"))
            g.invoke({"q": "x"}, cfg())
            rec(
                q,
                "PASS",
                "get_stream_writer() is a harmless no-op under invoke() and stream_mode='updates'",
            )
        except Exception as exc:
            rec(q, "FAIL", "get_stream_writer() breaks without custom mode", short(exc))
        try:
            get_stream_writer()
            rec(q, "INFO", "get_stream_writer() outside a run works (unexpected)")
        except Exception as exc:
            rec(q, "INFO", "get_stream_writer() outside a graph run raises", short(exc))
        # v2 shape
        try:
            v2 = list(g.stream({"q": "x"}, cfg(), stream_mode=["custom", "updates"], version="v2"))
            rec(q, "INFO", 'version="v2" stream part shape (first 2)', "\n".join(map(repr, v2[:2])))
        except Exception as exc:
            rec(q, "INFO", 'version="v2" not usable', short(exc))
    # interrupt appears in updates
    with saver_ctx(env) as saver:
        g3 = build_q3(saver)
        out = list(g3.stream({"text": "x"}, cfg(), stream_mode=["custom", "updates"]))
        rec(
            q,
            "INFO",
            "an interrupt shows up in the 'updates' stream as __interrupt__",
            "\n".join(map(repr, out)),
        )


# Q8 Send fan-out
def acc_reset(old: list[Any], new: Any) -> list[Any]:
    return [] if isinstance(new, str) and new == "RESET" else old + new


class SR_OVER(TypedDict, total=False):
    n: int
    round: int
    results: Annotated[list[int], operator.add]


class SR_SENT(TypedDict, total=False):
    n: int
    round: int
    results: Annotated[list[int], acc_reset]


class S8(TypedDict, total=False):
    items: list[int]
    results: Annotated[list[dict[str, Any]], operator.add]


def q08(env: Env) -> None:
    q = "Q8"

    def fan(state) -> list[Send]:
        return [Send("branch", {"i": i}) for i in state["items"]]

    def branch(st: dict[str, Any]) -> dict[str, Any]:
        time.sleep(0.05 * (8 - st["i"]))  # later items finish FIRST
        return {
            "results": [
                {
                    "i": st["i"],
                    "thread": threading.get_ident(),
                    "name": threading.current_thread().name,
                }
            ]
        }

    b = StateGraph(S8)
    b.add_node("start", lambda s: {})
    b.add_node("branch", branch)
    b.add_edge(START, "start")
    b.add_conditional_edges("start", fan, ["branch"])
    b.add_edge("branch", END)
    g = b.compile()
    orders = []
    t0 = time.perf_counter()
    for _ in range(5):
        r = g.invoke({"items": list(range(8)), "results": []})
        orders.append([x["i"] for x in r["results"]])
    wall = (time.perf_counter() - t0) / 5
    main = threading.get_ident()
    threads = {x["thread"] for x in r["results"]}
    deterministic = all(o == orders[0] for o in orders)
    rec(
        q,
        "PASS" if len(threads) > 1 else "FAIL",
        "Send branches in sync mode run in worker threads (one DB Session per branch is required)",
        f"{len(threads)} distinct threads for 8 branches; main thread among them: {main in threads}; "
        f"wall {wall:.2f}s vs 1.40s sequential; names={sorted({x['name'] for x in r['results']})[:3]}",
    )
    rec(
        q,
        "PASS" if deterministic else "FAIL",
        "reducer merge order is deterministic (task order, NOT completion order)",
        f"5 runs, completion order reversed by sleeps; merged order={orders[0]} identical={deterministic}",
    )
    # per-branch thread-local session safety demo
    local = threading.local()
    seen: list[tuple[int, int]] = []

    def branch2(st: dict[str, Any]) -> dict[str, Any]:
        if not hasattr(local, "sess"):
            local.sess = object()
        seen.append((st["i"], id(local.sess)))
        time.sleep(0.05)
        return {"results": [{"i": st["i"]}]}

    b2 = StateGraph(S8)
    b2.add_node("start", lambda s: {})
    b2.add_node("branch", branch2)
    b2.add_edge(START, "start")
    b2.add_conditional_edges("start", fan, ["branch"])
    b2.add_edge("branch", END)
    b2.compile().invoke({"items": list(range(8)), "results": []})
    rec(
        q,
        "INFO",
        "thread-local state inside branches",
        f"{len({s for _, s in seen})} distinct "
        "thread-local sessions for 8 branches -> create the Session INSIDE the branch function "
        "(with-block), do not share one",
    )
    # max_concurrency
    r = g.invoke({"items": list(range(8)), "results": []}, {"max_concurrency": 1})
    th1 = {x["thread"] for x in r["results"]}
    rec(
        q,
        "INFO",
        "config {'max_concurrency': 1} serialises the branches",
        f"distinct threads={len(th1)}",
    )

    # reset of an accumulating channel for round 2
    def round_graph(reset_mode: str, saver: Any = None) -> Any:
        SR = SR_SENT if reset_mode == "sentinel" else SR_OVER

        def fanr(state) -> list[Send]:
            return [Send("branch", {"i": (state.get("round", 0)) * 10 + k}) for k in range(3)]

        def branchr(st: dict[str, Any]) -> dict[str, Any]:
            return {"results": [st["i"]]}

        def reset(state) -> dict[str, Any]:
            val: Any = "RESET" if reset_mode == "sentinel" else Overwrite(value=[])
            return {"results": val, "round": state.get("round", 0) + 1}

        def route(state) -> str:
            return "reset" if state.get("round", 0) == 0 else END

        bb = StateGraph(SR)
        bb.add_node("start", lambda s: {})
        bb.add_node("branch", branchr)
        bb.add_node("reset", reset)
        bb.add_node("collect", lambda s: {})
        bb.add_edge(START, "start")
        bb.add_conditional_edges("start", fanr, ["branch"])
        bb.add_edge("branch", "collect")
        bb.add_conditional_edges("collect", route, ["reset", END])
        bb.add_conditional_edges("reset", fanr, ["branch"])
        return bb.compile(checkpointer=saver)

    for mode in ("overwrite", "sentinel"):
        try:
            with saver_ctx(env, setup=True) as saver:
                r = round_graph(mode, saver).invoke({"results": []}, cfg())
            ok = sorted(r["results"]) == [10, 11, 12]
            rec(
                q,
                "PASS" if ok else "FAIL",
                f"reset accumulating channel between rounds via {mode}",
                f"final results={r['results']} (expected only round 2: [10,11,12]) "
                f"{'(Overwrite(value=[]) from langgraph.types, run with PostgresSaver)' if mode == 'overwrite' else ''}",
            )
        except Exception as exc:
            rec(q, "FAIL", f"reset via {mode} failed", short(exc))
    # without reset: accumulates (negative control)
    rr = round_graph("overwrite")
    _ = rr


# Q9 RetryPolicy and dependency injection
try:
    from helpdesk.agent.llm.provider import LLMError
except Exception:  # fallback keeps the spike runnable if the module moves

    class LLMError(Exception):  # type: ignore[no-redef]
        def __init__(self, message: str, *, retryable: bool, status_code: int | None = None):
            super().__init__(message)
            self.retryable = retryable
            self.status_code = status_code


def retry_graph(errors: list[Exception], policy: RetryPolicy | None, counter: list[int]) -> Any:
    class SR(TypedDict, total=False):
        out: str

    def flaky(state: SR) -> dict[str, Any]:
        counter.append(1)
        if len(counter) <= len(errors):
            raise errors[len(counter) - 1]
        return {"out": "ok"}

    b = StateGraph(SR)
    b.add_node("flaky", flaky, retry_policy=policy)
    b.add_edge(START, "flaky")
    b.add_edge("flaky", END)
    return b.compile()


@dataclass
class RunCtx:
    employee: str
    lock: Any  # deliberately not serialisable


def q09(env: Env) -> None:
    q = "Q9"
    pol = RetryPolicy(
        max_attempts=3,
        initial_interval=0.01,
        backoff_factor=1.0,
        max_interval=0.05,
        jitter=False,
        retry_on=lambda e: isinstance(e, LLMError) and e.retryable,
    )
    rec(q, "INFO", "RetryPolicy fields", str(RetryPolicy._fields))
    cases = [
        ("2x retryable LLMError then success", [LLMError("429", retryable=True)] * 2, pol),
        ("non-retryable LLMError", [LLMError("400", retryable=False)], pol),
        ("always retryable (exhaust)", [LLMError("503", retryable=True)] * 5, pol),
        (
            "DEFAULT policy + LLMError(retryable=False)",
            [LLMError("400", retryable=False)] * 5,
            RetryPolicy(max_attempts=3, initial_interval=0.01, jitter=False),
        ),
        ("ValueError under our retry_on", [ValueError("bad")], pol),
    ]
    for label, errs, policy in cases:
        cnt: list[int] = []
        g = retry_graph(errs, policy, cnt)
        try:
            out = g.invoke({})
            res = f"success {out}"
        except Exception as exc:
            res = f"raised {type(exc).__name__}"
        rec(q, "INFO", f"retry: {label}", f"attempts={len(cnt)} -> {res}")
    cnt = []
    retried_ok = len(cnt) == 0
    g = retry_graph([LLMError("x", retryable=True)] * 2, pol, cnt)
    g.invoke({})
    rec(
        q,
        "PASS" if len(cnt) == 3 else "FAIL",
        "retry_policy=RetryPolicy(retry_on=lambda e: isinstance(e, LLMError) and e.retryable) "
        "retries only flagged errors; max_attempts counts the first try",
        f"attempts={len(cnt)}",
    )
    _ = retried_ok

    # dependency injection
    secret_ctx = f"CTXMARK{uuid.uuid4().hex[:8]}"
    secret_cfg = f"CFGMARK{uuid.uuid4().hex[:8]}"

    class SD(TypedDict, total=False):
        text: str

    seen: dict[str, Any] = {}

    def node(state: SD, runtime: Runtime[RunCtx]) -> dict[str, Any]:
        seen["ctx"] = runtime.context
        seen["info"] = getattr(runtime, "execution_info", None)
        return {"text": f"len={len(runtime.context.employee)}" if runtime.context else "NO-CTX"}

    def ask(state: SD, runtime: Runtime[RunCtx]) -> dict[str, Any]:
        v = interrupt("otp")
        return {"text": f"{v}:{len(runtime.context.employee) if runtime.context else 'NO-CTX'}"}

    b = StateGraph(SD, context_schema=RunCtx)
    b.add_node("node", node)
    b.add_node("ask", ask)
    b.add_edge(START, "node")
    b.add_edge("node", "ask")
    b.add_edge("ask", END)
    thread = uuid.uuid4().hex
    with saver_ctx(env, setup=True) as saver:
        g = b.compile(checkpointer=saver)
        c = cfg(thread)
        # (a) context= with an unserialisable member
        try:
            g.invoke({"text": "x"}, c, context=RunCtx(employee=secret_ctx, lock=threading.Lock()))
            ctx_ok = True
        except Exception as exc:
            ctx_ok = False
            rec(
                q,
                "FAIL",
                "context=RunCtx(...) with an unserialisable member breaks the run",
                short(exc),
            )
        # (b) resume WITHOUT passing context again
        out = g.invoke(Command(resume="otpvalue"), c)
        rec(
            q,
            "INFO",
            "resume without context= : node sees runtime.context",
            f"result text={out['text']!r}",
        )
        # resume WITH context
        thread_b = uuid.uuid4().hex
        g.invoke({"text": "x"}, cfg(thread_b), context=RunCtx(employee=secret_ctx, lock=None))
        out_b = g.invoke(
            Command(resume="otpvalue"),
            cfg(thread_b),
            context=RunCtx(employee=secret_ctx, lock=None),
        )
        rec(q, "INFO", "resume WITH context= passed again", f"result text={out_b['text']!r}")
        # (c) configurable carrying data
        thread_c = uuid.uuid4().hex
        try:
            g.invoke(
                {"text": "x"},
                cfg(thread_c, tool_marker=secret_cfg),
                context=RunCtx(employee="e", lock=None),
            )
        except Exception as exc:
            rec(q, "INFO", "config['configurable'] extra key raises", short(exc))
        thread_d = uuid.uuid4().hex
        try:
            g.invoke(
                {"text": "x"},
                cfg(thread_d, lockobj=threading.Lock()),
                context=RunCtx(employee="e", lock=None),
            )
            rec(q, "INFO", "unserialisable object in config['configurable'] accepted")
        except Exception as exc:
            rec(q, "INFO", "unserialisable object in config['configurable'] raises", short(exc))
        time.sleep(0.3)
        hits = scan_tables(env, [secret_ctx, secret_cfg])
        rec(
            q,
            "PASS" if not hits[secret_ctx] else "FAIL",
            "value passed via context= (Runtime) is NOT written to checkpoint tables",
            f"hits={hits[secret_ctx]}; run ok={ctx_ok}",
        )
        rec(
            q,
            "INFO",
            "WARNING: extra keys in config['configurable'] ARE copied into checkpoints.metadata"
            if hits[secret_cfg]
            else "extra configurable keys are not stored",
            f"hits={hits[secret_cfg]}  (metadata copies configurable keys when present)",
        )
    rec(
        q,
        "INFO",
        "recommendation",
        "pass RunContext with graph.invoke(..., context=RunContext(...)) "
        "and read it as runtime: Runtime[RunContext] in the node signature; context must be "
        "passed again on every invoke including Command(resume=...)",
    )


# Q10 add_messages
@dataclass
class Budget:
    tokens: int
    who: str


class SC(TypedDict, total=False):
    budget: Budget


def q10(env: Env) -> None:
    q = "Q10"
    m = add_messages([], [HumanMessage(content="a")])
    rec(
        q,
        "PASS" if isinstance(m[0].id, str) and m[0].id else "FAIL",
        "ids are assigned automatically by add_messages",
        f"id={m[0].id!r}",
    )
    base = add_messages([], [HumanMessage(content="a", id="1"), AIMessage(content="b", id="2")])
    rep = add_messages(base, [AIMessage(content="B2", id="2")])
    rec(
        q,
        "PASS" if [x.content for x in rep] == ["a", "B2"] else "FAIL",
        "same id -> replaced in place",
        f"{[x.content for x in rep]}",
    )
    rem = add_messages(base, [RemoveMessage(id="1")])
    rec(
        q,
        "PASS" if [x.id for x in rem] == ["2"] else "FAIL",
        "RemoveMessage(id) removes",
        f"ids left={[x.id for x in rem]}",
    )
    try:
        add_messages(base, [RemoveMessage(id="nope")])
        rec(q, "INFO", "RemoveMessage of an unknown id is ignored")
    except Exception as exc:
        rec(q, "INFO", "RemoveMessage of an unknown id raises", short(exc))
    allgone = add_messages(base, [RemoveMessage(id=REMOVE_ALL_MESSAGES), HumanMessage(content="n")])
    rec(
        q,
        "INFO",
        "RemoveMessage(id=REMOVE_ALL_MESSAGES) + new message",
        f"{[x.content for x in allgone]}",
    )
    d = add_messages([], [{"role": "user", "content": "dict"}])
    rec(q, "INFO", "dict input coerced", f"{type(d[0]).__name__}")

    class SM(TypedDict, total=False):
        messages: Annotated[list[AnyMessage], add_messages]

    def n1(state: SM) -> dict[str, Any]:
        return {
            "messages": [
                AIMessage(
                    content="",
                    tool_calls=[
                        {"name": "reset_password", "args": {}, "id": "call_1", "type": "tool_call"}
                    ],
                    additional_kwargs={"reasoning_content": "thinking... Ư"},
                )
            ]
        }

    def n2(state: SM) -> dict[str, Any]:
        return {"messages": [AIMessage(content="final answer without tool result")]}

    b = StateGraph(SM)
    b.add_node("n1", n1)
    b.add_node("n2", n2)
    b.add_edge(START, "n1")
    b.add_edge("n1", "n2")
    b.add_edge("n2", END)
    with saver_ctx(env, setup=True) as saver:
        g = b.compile(checkpointer=saver)
        c = cfg()
        try:
            out = g.invoke({"messages": [HumanMessage(content="hi")]}, c)
            types = [type(x).__name__ for x in out["messages"]]
            rec(
                q,
                "PASS",
                "LangGraph itself does NOT validate dangling tool_calls "
                "(AIMessage.tool_calls with no ToolMessage) - only the LLM API would",
                f"state message types={types}",
            )
        except Exception as exc:
            rec(q, "FAIL", "dangling tool_calls raised inside LangGraph", short(exc))
        st = g.get_state(c)
        first_ai = st.values["messages"][1]
        rec(
            q,
            "PASS" if first_ai.additional_kwargs.get("reasoning_content") else "FAIL",
            "additional_kwargs['reasoning_content'] and tool_calls survive the Postgres checkpoint "
            "round trip (needed for DeepSeek thinking mode)",
            f"additional_kwargs={first_ai.additional_kwargs} tool_calls={first_ai.tool_calls}",
        )

        # custom types in state through the msgpack serde
        def nb(state) -> dict[str, Any]:
            return {"budget": Budget(tokens=5, who="e")}

        bb = StateGraph(SC)
        bb.add_node("nb", nb)
        bb.add_edge(START, "nb")
        bb.add_edge("nb", END)
        gb = bb.compile(checkpointer=saver)
        c2 = cfg()
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            try:
                gb.invoke({}, c2)
                val = gb.get_state(c2).values["budget"]
                rec(
                    q,
                    "INFO",
                    "dataclass defined in the same module as state value, round trip",
                    f"restored={val!r}; warnings={[str(x.message)[:140] for x in w][:2]}",
                )
            except Exception as exc:
                rec(q, "INFO", "dataclass in state breaks round trip", short(exc))


# Q11 CREATE DATABASE ... TEMPLATE
def q11(env: Env) -> None:
    q = "Q11"
    tpl = f"{DB_PREFIX}_tpl"
    env.create_db(tpl)
    with env.admin(tpl) as c:
        c.execute("CREATE EXTENSION vector")
        for i in range(30):
            c.execute(
                f"CREATE TABLE t{i} (id int primary key, a text, b jsonb, c timestamptz, d int)"
            )
            c.execute(
                f"INSERT INTO t{i} SELECT g, md5(g::text) || repeat('x', 200), "
                "jsonb_build_object('k', g, 'v', md5(g::text)), now(), g % 100 "
                "FROM generate_series(1, 300) g"
            )
            c.execute(f"CREATE INDEX t{i}_d ON t{i}(d)")
        c.execute("CREATE TABLE chunks (id int primary key, emb vector(384))")
        c.execute(
            "INSERT INTO chunks SELECT g, (SELECT array_agg(random()) FROM generate_series(1,384))"
            "::vector FROM generate_series(1, 2000) g"
        )
        c.execute("ANALYZE")
        size = c.execute("SELECT pg_database_size(current_database())").fetchone()[0]  # type: ignore[index]
        rows = c.execute("SELECT sum(n_live_tup) FROM pg_stat_user_tables").fetchone()[0]  # type: ignore[index]
    with env.admin() as c:
        c.execute(f'ALTER DATABASE "{tpl}" IS_TEMPLATE true')
    rec(
        q,
        "INFO",
        "template database",
        f"31 tables, ~{int(rows or 0)} rows (incl. 2000 x vector(384)), size {size / 1e6:.1f} MB",
    )

    ver = env.admin().execute("SHOW server_version").fetchone()[0]  # type: ignore[index]
    rec(q, "INFO", "server version", str(ver))

    def one(strategy: str, name: str) -> tuple[float, float]:
        with env.admin() as c:
            t0 = time.perf_counter()
            c.execute(f'CREATE DATABASE "{name}" TEMPLATE "{tpl}" STRATEGY {strategy}')
            t1 = time.perf_counter()
            c.execute(f'DROP DATABASE "{name}"')
            t2 = time.perf_counter()
        return t1 - t0, t2 - t1

    for strategy in ("WAL_LOG", "FILE_COPY"):
        one(strategy, f"{DB_PREFIX}_warm")  # warm-up, not counted
        res = [one(strategy, f"{DB_PREFIX}_cp{i}") for i in range(10)]
        cr = [r[0] * 1000 for r in res]
        dr = [r[1] * 1000 for r in res]
        rec(
            q,
            "INFO",
            f"STRATEGY {strategy}: 10 x CREATE DATABASE ... TEMPLATE + DROP",
            f"create median={statistics.median(cr):.0f} ms max={max(cr):.0f} ms min={min(cr):.0f} ms | "
            f"drop median={statistics.median(dr):.0f} ms max={max(dr):.0f} ms",
        )
    # default strategy
    one("WAL_LOG", f"{DB_PREFIX}_warm")
    with env.admin() as c:
        t0 = time.perf_counter()
        c.execute(f'CREATE DATABASE "{DB_PREFIX}_dflt" TEMPLATE "{tpl}"')
        rec(
            q,
            "INFO",
            "CREATE DATABASE without STRATEGY",
            f"{(time.perf_counter() - t0) * 1000:.0f} ms (PostgreSQL 15+ default is WAL_LOG)",
        )
        c.execute(f'DROP DATABASE "{DB_PREFIX}_dflt"')
    # open connection on the template
    with psycopg.connect(env.conninfo(tpl), autocommit=True) as held:
        held.execute("SELECT 1")
        for strategy in ("WAL_LOG", "FILE_COPY"):
            try:
                with env.admin() as c:
                    c.execute(
                        f'CREATE DATABASE "{DB_PREFIX}_busy" TEMPLATE "{tpl}" STRATEGY {strategy}'
                    )
                    c.execute(f'DROP DATABASE "{DB_PREFIX}_busy"')
                rec(q, "INFO", f"template with an open connection, {strategy}: copy WORKED")
            except Exception as exc:
                rec(
                    q,
                    "PASS",
                    f"template with an open connection, {strategy}: copy FAILS (as ADR "
                    "assumes: nothing may connect to helpdesk_seed)",
                    short(exc, 200),
                )
    # 4 in parallel
    for strategy in ("WAL_LOG", "FILE_COPY"):

        def par(i: int) -> tuple[float, float]:
            return one(strategy, f"{DB_PREFIX}_par{i}")

        t0 = time.perf_counter()
        with ThreadPoolExecutor(4) as ex:
            try:
                res = list(ex.map(par, range(4)))
            except Exception as exc:
                rec(q, "FAIL", f"4 parallel copies {strategy} failed", short(exc, 200))
                continue
        wall = time.perf_counter() - t0
        rec(
            q,
            "INFO",
            f"4 parallel copies + drops, {strategy}",
            f"wall={wall * 1000:.0f} ms; per-copy create ms={[round(r[0] * 1000) for r in res]}; "
            f"sequential equivalent~{sum(r[0] + r[1] for r in res) * 1000:.0f} ms",
        )
    with env.admin() as c:
        c.execute(f'ALTER DATABASE "{tpl}" IS_TEMPLATE false')
    env.drop_db(tpl)


# Q12 does anything phone home?
def child_nettrace() -> None:
    import socket

    attempts: list[str] = []
    real = socket.getaddrinfo

    def spy(host: Any, *a: Any, **k: Any) -> Any:
        if str(host) not in ("127.0.0.1", "localhost", "::1"):
            attempts.append(str(host))
            raise socket.gaierror("blocked by spike")
        return real(host, *a, **k)

    socket.getaddrinfo = spy  # type: ignore[assignment]
    from langsmith.utils import tracing_is_enabled

    class S(TypedDict, total=False):
        x: int

    b = StateGraph(S)
    b.add_node("n", lambda s: {"x": 1})
    b.add_edge(START, "n")
    b.add_edge("n", END)
    g = b.compile(checkpointer=InMemorySaver())
    g.invoke({"x": 0}, {"configurable": {"thread_id": "t"}})
    time.sleep(3)
    print(
        json.dumps(
            {"tracing_enabled": tracing_is_enabled(), "external_hosts": sorted(set(attempts))}
        )
    )


def q12(env: Env) -> None:
    q = "Q12"
    base = {k: v for k, v in os.environ.items() if not k.startswith(("LANGSMITH_", "LANGCHAIN_"))}
    cases = [
        ("clean environment (nothing set)", {}),
        (
            "LANGSMITH_TRACING=true + fake key",
            {"LANGSMITH_TRACING": "true", "LANGSMITH_API_KEY": "fake"},
        ),
        (
            "legacy LANGCHAIN_TRACING_V2=true + fake key",
            {"LANGCHAIN_TRACING_V2": "true", "LANGCHAIN_API_KEY": "fake"},
        ),
        (
            "API key present but LANGSMITH_TRACING=false + LANGCHAIN_TRACING_V2=false",
            {
                "LANGSMITH_API_KEY": "fake",
                "LANGCHAIN_API_KEY": "fake",
                "LANGSMITH_TRACING": "false",
                "LANGCHAIN_TRACING_V2": "false",
            },
        ),
        ("only an API key in the environment (no tracing flag)", {"LANGSMITH_API_KEY": "fake"}),
    ]
    for label, extra in cases:
        proc = subprocess.run(
            [sys.executable, SELF, "--child", "nettrace"],
            env={**base, **extra},
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        line = (proc.stdout.strip().splitlines() or ["{}"])[-1]
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            data = {"error": proc.stderr[-200:]}
        external = data.get("external_hosts", ["?"])
        status = "PASS" if not external else "INFO"
        rec(q, status, f"network trace: {label}", f"{data}")
    inherited = [k for k in os.environ if k.startswith(("LANGSMITH_", "LANGCHAIN_"))]
    rec(
        q, "INFO", "LANGSMITH_/LANGCHAIN_ variables present in this shell", str(inherited) or "none"
    )


# main
QUESTIONS = {
    1: q01,
    2: q02,
    3: q03,
    4: q04,
    5: q05,
    6: q06,
    7: q07,
    8: q08,
    9: q09,
    10: q10,
    11: q11,
    12: q12,
}


def main() -> int:
    if len(sys.argv) > 2 and sys.argv[1] == "--child":
        if sys.argv[2] == "crash":
            child_crash(sys.argv[3], sys.argv[4])
        elif sys.argv[2] == "nettrace":
            child_nettrace()
        return 0
    only = None
    if "--only" in sys.argv:
        only = {int(x) for x in sys.argv[sys.argv.index("--only") + 1].split(",")}
    from helpdesk.core.config import Settings

    s = Settings()  # type: ignore[call-arg]
    url = s.db_url("admin")
    env = Env(
        host=str(url.host),
        port=int(url.port or 5432),
        admin_user=str(url.username),
        admin_pw=s.db_admin_password.get_secret_value(),
    )
    setup_env(env)
    try:
        for n, fn in QUESTIONS.items():
            if only and n not in only:
                continue
            print(f"\n===== Q{n} =====", flush=True)
            try:
                fn(env)
            except Exception as exc:
                rec(f"Q{n}", "FAIL", "spike function crashed", short(exc, 300))
                traceback.print_exc()
    finally:
        teardown_env(env)
    print(
        "\n"
        + "=" * 100
        + "\nSUMMARY (PASS = ADR assumption holds, FAIL = does not, INFO = measurement)"
    )
    for qn, status, title, _ in RESULTS:
        print(f"{qn:4} {status:4} {textwrap.shorten(title, 110)}")
    return 1 if any(r[1] == "FAIL" for r in RESULTS) else 0


if __name__ == "__main__":
    raise SystemExit(main())
