"""FR-TKT-08 without a scheduler: the API closes due tickets once at startup, the CLI on demand."""

import asyncio
import logging
from contextlib import contextmanager
from datetime import timedelta
from types import SimpleNamespace

import pytest
from api_support import add_resolved_ticket, add_ticket
from fastapi import FastAPI
from sqlalchemy import select
from typer.testing import CliRunner

from helpdesk.api import app as api_app
from helpdesk.api.config import ApiSettings
from helpdesk.api.deps import AppCore
from helpdesk.cli import app as cli_app
from helpdesk.core.config import IdentityProvider
from helpdesk.models.itsm import Ticket

pytestmark = pytest.mark.db


def status_of(owner_session, number: str) -> str:
    owner_session.expire_all()
    return owner_session.scalars(select(Ticket.status).where(Ticket.number == number)).one()


def test_the_api_closes_due_tickets_when_it_starts(api, world, rc, owner_session, frozen_clock):
    due = add_resolved_ticket(rc, world.alice)
    frozen_clock.advance(timedelta(days=10))
    fresh = add_resolved_ticket(rc, world.bob)

    api_app._run_ticket_lifecycle_at_startup(api.core)

    assert (status_of(owner_session, due), status_of(owner_session, fresh)) == (
        "closed",
        "resolved",
    )


def test_a_failure_at_startup_is_logged_and_does_not_stop_the_api(
    api, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
):
    def broken(*_: object) -> list[str]:
        raise RuntimeError("database gone")

    monkeypatch.setattr(api_app, "run_ticket_lifecycle", broken)

    with caplog.at_level(logging.ERROR):
        api_app._run_ticket_lifecycle_at_startup(api.core)

    assert "ticket lifecycle at startup failed" in caplog.text


def test_a_ticket_nobody_touched_is_shown_overdue_and_flagged_at_the_next_start(
    api, world, rc, owner_session, frozen_clock
):
    number = add_ticket(rc, world.alice)
    alice, dave = api.browser(), api.browser()
    alice.login(world.alice)
    dave.login(world.dave)

    def shown() -> set[bool]:
        pages = [alice.get("/tickets").json(), dave.get("/desk/tickets").json()]
        rows = [row for page in pages for row in page["items"] if row["number"] == number]
        assert len(rows) == 2
        rows += [alice.get(f"/tickets/{number}").json(), dave.get(f"/desk/tickets/{number}").json()]
        return {row["sla_breached"] for row in rows}

    def stored() -> bool:
        owner_session.expire_all()
        return owner_session.scalars(
            select(Ticket.sla_breached).where(Ticket.number == number)
        ).one()

    assert shown() == {False}
    frozen_clock.advance(timedelta(days=30))
    alice.login(world.alice)
    dave.login(world.dave)

    assert (shown(), stored()) == ({True}, False)
    api_app._run_ticket_lifecycle_at_startup(api.core)
    assert (shown(), stored()) == ({True}, True)


def test_the_admin_command_closes_due_tickets_of_the_given_database(
    world, rc, owner_session, test_database: str, monkeypatch: pytest.MonkeyPatch
):
    # The CLI reads the real clock; the ticket was resolved on the frozen test date, long ago.
    number = add_resolved_ticket(rc, world.alice)
    monkeypatch.setenv("DB_NAME", test_database)

    first = CliRunner().invoke(cli_app, ["close-resolved-tickets", "--database", test_database])
    second = CliRunner().invoke(cli_app, ["run-housekeeping", "--database", test_database])

    assert first.exit_code == 0, first.output
    assert f"closed 1 ticket(s): {number}" in first.output
    assert "closed 0 ticket(s)" in second.output
    assert "expired 0 approval(s): -" in first.output
    assert status_of(owner_session, number) == "closed"


@pytest.mark.parametrize(
    ("problem", "shown"),
    [("unrouted", "no eligible approver: APR-1"), ("skipped", "skipped (see the log): APR-1")],
)
def test_the_admin_command_fails_when_an_approval_needs_attention(
    test_database: str, monkeypatch: pytest.MonkeyPatch, problem: str, shown: str
):
    keys = ("closed", "resolved", "overdue", "expired", "reassigned", "unrouted", "skipped")
    report = {key: ["APR-1"] if key == problem else [] for key in keys}
    monkeypatch.setattr("helpdesk.cli.run_ticket_lifecycle", lambda *_: report)
    monkeypatch.setenv("DB_NAME", test_database)

    result = CliRunner().invoke(cli_app, ["close-resolved-tickets", "--database", test_database])

    assert result.exit_code == 1
    assert shown in result.output


def test_the_admin_command_refuses_a_database_that_is_not_managed():
    result = CliRunner().invoke(cli_app, ["close-resolved-tickets", "--database", "postgres"])

    assert result.exit_code == 2


def test_the_production_lifespan_runs_the_ticket_lifecycle_once_at_startup(
    api, monkeypatch: pytest.MonkeyPatch
):
    real = api.core
    calls: list[tuple[object, object]] = []
    closed_with: list[object] = []

    @contextmanager
    def fake_runtime(rc):
        yield SimpleNamespace(lock_timeout=None)

    checked: list[object] = []
    logging_set_up: list[object] = []
    monkeypatch.setattr(api_app, "configure_logging", lambda: logging_set_up.append(True))
    fake_rc = SimpleNamespace(
        clock=real.rc.clock,
        engine=object(),
        settings=SimpleNamespace(identity_provider=IdentityProvider.SIMULATED),
        close=lambda: closed_with.append(True),
    )
    monkeypatch.setattr(api_app, "check_configured_model", checked.append)
    ready: list[tuple[object, object]] = []
    monkeypatch.setattr(api_app, "require_ready", lambda *args: ready.append(args))
    monkeypatch.setattr(api_app, "build_configured_run_context", lambda: fake_rc)
    monkeypatch.setattr(api_app, "open_configured_runtime", fake_runtime)
    monkeypatch.setattr(
        api_app, "run_ticket_lifecycle", lambda rc, policy: calls.append((rc, policy)) or {}
    )
    application = FastAPI()

    async def start_and_stop() -> AppCore:
        async with api_app._production_core_lifespan(ApiSettings())(application):
            return application.state.core

    core = asyncio.run(start_and_stop())

    assert len(calls) == 1
    assert calls[0][0] is fake_rc and calls[0][1] is core.policy
    assert closed_with == [True]
    assert checked == [fake_rc.settings]
    assert ready == [(fake_rc.engine, fake_rc.settings)]
    assert logging_set_up == [True]
