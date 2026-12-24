"""An approval executing while its beneficiary is offboarded, as two real transactions, in both
orders (BR-12, BR-13): whoever commits last, the account ends disabled and without groups, and no
request of theirs stays open."""

import threading

import pytest
from access_rows import agent_login_ctx, approvals_of, conversation_for, portal_ctx
from catalog_rows import add_item
from people_rows import build_people_world, groups_of
from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.models.catalog import CatalogRequest
from helpdesk.models.org import Account, Employee
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.people import employee_lifecycle
from helpdesk.services.requests import access, approvals, catalog

WHY = "Cần dùng cho công việc đang làm với khách hàng."
BLOCKED_SECONDS = 2
DONE_SECONDS = 30
KINDS = ("access", "catalog")


@pytest.fixture
def pw(owner_session):
    return build_people_world(owner_session)


class Background:
    """One operation in its own thread and transaction; an exception fails the test on join."""

    def __init__(self, app_engine, operation):
        self.done = threading.Event()
        self.errors: list[BaseException] = []

        def run() -> None:
            try:
                with Session(app_engine) as session, session.begin():
                    operation(session)
            except BaseException as error:  # reported by join, in the test's thread
                self.errors.append(error)
            finally:
                self.done.set()

        self.thread = threading.Thread(target=run)
        self.thread.start()

    def join(self) -> None:
        self.thread.join(timeout=DONE_SECONDS)
        assert self.done.is_set()
        assert self.errors == []


def file_request(kind, app_engine, owner_session, pw, clock) -> tuple[int, Employee]:
    conversation = conversation_for(owner_session, pw.alice)
    if kind == "catalog":
        add_item(owner_session, "SW-PAID", policy="approval_required", subcategory="license")
    owner_session.commit()
    ctx = agent_login_ctx(pw.alice, conversation)
    with Session(app_engine) as session, session.begin():
        if kind == "access":
            access.request_access(
                session,
                ctx,
                resource_code="KD-HOPDONG",
                justification=WHY,
                policy=PolicyEngine(clock),
                clock=clock,
            )
        else:
            catalog.request_item(
                session,
                ctx,
                item_code="SW-PAID",
                justification=WHY,
                policy=PolicyEngine(clock),
                clock=clock,
            )
    approval = approvals_of(owner_session)[0]
    return approval.id, owner_session.get_one(Employee, approval.approver_id)


def approve(approval_id, approver, clock, *, expected=True):
    def operation(session):
        # A caller that has read the beneficiary already: the rules must not trust these copies.
        seen = session.scalars(select(Account)).all(), session.scalars(select(Employee)).all()
        assert all(seen)
        result = approvals.decide(
            session,
            portal_ctx(approver),
            approval_id,
            approve=True,
            note=None,
            policy=PolicyEngine(clock),
            clock=clock,
        )
        assert result.ok is expected

    return operation


def offboard(pw, clock):
    def operation(session):
        result = employee_lifecycle.offboard(
            session, portal_ctx(pw.hr), "NV0001", policy=PolicyEngine(clock), clock=clock
        )
        assert result.ok

    return operation


def open_catalog_requests(session) -> list[str]:
    session.expire_all()
    query = select(CatalogRequest.status).where(
        CatalogRequest.status.in_(["pending_approval", "queued"])
    )
    return list(session.scalars(query))


def account_status(session, employee) -> str:
    session.expire_all()
    return session.scalars(select(Account.status).where(Account.employee_id == employee.id)).one()


@pytest.mark.parametrize("kind", KINDS)
def test_an_approval_arriving_during_offboarding_finds_the_request_closed(
    kind, pw, app_engine, owner_session, frozen_clock
):
    approval_id, approver = file_request(kind, app_engine, owner_session, pw, frozen_clock)

    with Session(app_engine) as leaving:
        offboard(pw, frozen_clock)(leaving)
        approving = Background(
            app_engine, approve(approval_id, approver, frozen_clock, expected=False)
        )
        finished_too_early = approving.done.wait(timeout=BLOCKED_SECONDS)
        leaving.commit()
    approving.join()

    assert not finished_too_early
    assert approvals_of(owner_session)[0].status == "expired"
    assert open_catalog_requests(owner_session) == []
    assert account_status(owner_session, pw.alice) == "disabled"
    assert groups_of(owner_session, pw.alice) == []


@pytest.mark.parametrize("kind", KINDS)
def test_offboarding_waits_for_an_approval_already_executing(
    kind, pw, app_engine, owner_session, frozen_clock, monkeypatch
):
    approval_id, approver = file_request(kind, app_engine, owner_session, pw, frozen_clock)
    checked, release = threading.Event(), threading.Event()
    claim = approvals._claim_for_execution

    def pause_after_the_rules(*args):
        checked.set()
        release.wait(timeout=DONE_SECONDS)
        return claim(*args)

    monkeypatch.setattr(approvals, "_claim_for_execution", pause_after_the_rules)
    approving = Background(app_engine, approve(approval_id, approver, frozen_clock))
    assert checked.wait(timeout=DONE_SECONDS)
    leaving = Background(app_engine, offboard(pw, frozen_clock))
    finished_too_early = leaving.done.wait(timeout=BLOCKED_SECONDS)
    release.set()
    approving.join()
    leaving.join()

    assert not finished_too_early
    assert approvals_of(owner_session)[0].status == "executed"
    assert open_catalog_requests(owner_session) == []
    assert account_status(owner_session, pw.alice) == "disabled"
    assert groups_of(owner_session, pw.alice) == []


def test_offboarding_and_an_approval_take_their_locks_in_the_same_order(
    pw, app_engine, owner_session, frozen_clock, monkeypatch
):
    """The approval holds its request and has yet to lock the account: offboarding must wait for
    the request before it takes the account, or the two deadlock."""
    approval_id, approver = file_request("access", app_engine, owner_session, pw, frozen_clock)
    holding, release = threading.Event(), threading.Event()
    lock_account = approvals._lock_beneficiary_account

    def pause_before_the_account(*args):
        holding.set()
        release.wait(timeout=DONE_SECONDS)
        lock_account(*args)

    monkeypatch.setattr(approvals, "_lock_beneficiary_account", pause_before_the_account)
    approving = Background(app_engine, approve(approval_id, approver, frozen_clock))
    assert holding.wait(timeout=DONE_SECONDS)
    leaving = Background(app_engine, offboard(pw, frozen_clock))
    leaving.done.wait(timeout=BLOCKED_SECONDS)
    release.set()
    approving.join()
    leaving.join()

    assert approvals_of(owner_session)[0].status == "executed"
    assert groups_of(owner_session, pw.alice) == []
