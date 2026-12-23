from datetime import timedelta

import pytest
from api_support import PASSWORD, build_api_world, give_account, username_of
from sqlalchemy import select

from helpdesk.core.errors import DomainError
from helpdesk.models.audit import AuditLog
from helpdesk.models.org import Account
from helpdesk.policy.context import Action, ActionContext, ActionType, Channel
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.policy.rules._decisions import block
from helpdesk.policy.rules.base import RuleInput, RuleKind
from helpdesk.services.identity import authentication


class DenyAuthentication:
    id = "TEST-AUTH"
    kind: RuleKind = "invariant"
    channels: frozenset[Channel] = frozenset({"portal"})

    def applies_to(self, action: Action) -> bool:
        return action.type in (ActionType.LOGIN, ActionType.CHANGE_OWN_PASSWORD)

    def evaluate(self, inp: RuleInput) -> Decision | None:
        return block(self.id, "denied", "test_denial", "Bị chặn.")


ANONYMOUS = ActionContext(channel="portal", source_key="s")


@pytest.fixture
def people(owner_session):
    return build_api_world(owner_session)


def account_of(session, employee) -> Account:
    session.expire_all()
    return session.scalars(select(Account).where(Account.employee_id == employee.id)).one()


def login(session, frozen_clock, employee, password=PASSWORD, policy=None):
    return authentication.login(
        session,
        ANONYMOUS,
        username=username_of(employee),
        password=password,
        policy=policy or PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )


def test_a_right_password_resets_the_failure_counter(session, people, frozen_clock):
    for _ in range(3):
        login(session, frozen_clock, people.alice, "sai")
    assert account_of(session, people.alice).failed_login_count == 3

    result = login(session, frozen_clock, people.alice)

    assert result.status == "ok"
    assert account_of(session, people.alice).failed_login_count == 0


def test_the_fifth_wrong_password_locks_with_a_deadline(session, people, frozen_clock):
    for _ in range(4):
        login(session, frozen_clock, people.alice, "sai")

    fifth = login(session, frozen_clock, people.alice, "sai")

    assert fifth.status == "locked"
    assert fifth.locked_until == frozen_clock.now() + authentication.LOGIN_LOCK_DURATION
    account = account_of(session, people.alice)
    assert (account.status, account.lock_reason) == ("locked", "failed_logins")


def test_wrong_passwords_on_a_locked_account_do_not_extend_the_lock(session, people, frozen_clock):
    for _ in range(5):
        login(session, frozen_clock, people.alice, "sai")
    deadline = account_of(session, people.alice).locked_until

    for _ in range(3):
        assert login(session, frozen_clock, people.alice, "sai").status == "invalid_credentials"

    assert account_of(session, people.alice).locked_until == deadline


def test_the_lock_ends_by_itself_but_a_security_hold_does_not(session, people, frozen_clock):
    for _ in range(5):
        login(session, frozen_clock, people.alice, "sai")
    give_account(session, people.bob, status="locked", lock_reason="security_hold")
    frozen_clock.advance(authentication.LOGIN_LOCK_DURATION + timedelta(seconds=1))

    assert login(session, frozen_clock, people.alice).status == "ok"
    assert login(session, frozen_clock, people.bob).status == "locked"


def test_an_account_without_a_password_cannot_log_in_and_is_not_counted(
    session, people, frozen_clock
):
    give_account(session, people.alice, status="not_provisioned", password_hash=None)

    result = login(session, frozen_clock, people.alice, "bat-ky")

    assert result.status == "invalid_credentials"
    assert account_of(session, people.alice).failed_login_count == 0


def test_a_terminated_employee_cannot_log_in(session, people, frozen_clock):
    people.alice.employment_status = "terminated"
    session.merge(people.alice)

    assert login(session, frozen_clock, people.alice).status == "disabled"


def test_a_refusal_by_a_rule_is_audited_and_changes_nothing(session, people, frozen_clock):
    policy = PolicyEngine(frozen_clock, rules=(DenyAuthentication(),))

    result = login(session, frozen_clock, people.alice, PASSWORD, policy=policy)

    assert result.status == "denied"
    assert account_of(session, people.alice).failed_login_count == 0
    row = session.scalars(select(AuditLog).where(AuditLog.action == "auth.login")).one()
    assert (row.outcome, row.rule_ids) == ("denied", ["TEST-AUTH"])


def test_the_success_row_names_the_person_and_holds_no_secret(session, people, frozen_clock):
    login(session, frozen_clock, people.alice)

    row = session.scalars(select(AuditLog).where(AuditLog.action == "auth.login")).one()

    assert (row.outcome, row.actor_id) == ("success", people.alice.id)
    assert PASSWORD not in str(row.details)


def test_a_session_stops_when_the_password_stamp_changes(session, people, frozen_clock):
    stamp = authentication.login(
        session,
        ANONYMOUS,
        username=username_of(people.alice),
        password=PASSWORD,
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    ).password_stamp
    assert authentication.session_account(session, people.alice.id, stamp) is not None

    account_of(session, people.alice).password_changed_at = frozen_clock.now() + timedelta(days=1)
    session.flush()

    assert authentication.session_account(session, people.alice.id, stamp) is None


def portal(employee) -> ActionContext:
    return ActionContext(
        channel="portal", actor_employee_id=employee.id, authenticated_employee_id=employee.id
    )


def test_changing_the_password_stores_a_new_hash_and_never_the_text(session, people, frozen_clock):
    result = authentication.change_own_password(
        session,
        portal(people.alice),
        current_password=PASSWORD,
        new_password="Mat-khau-hoan-toan-moi-3",
        policy=PolicyEngine(frozen_clock),
        clock=frozen_clock,
    )

    assert result.status == "ok"
    account = account_of(session, people.alice)
    assert account.password_hash is not None
    assert "Mat-khau-hoan-toan-moi-3" not in account.password_hash
    row = session.scalars(select(AuditLog).where(AuditLog.action == "auth.change_password")).one()
    assert "Mat-khau" not in str(row.details)


def test_a_weak_new_password_raises_before_anything_is_written(session, people, frozen_clock):
    with pytest.raises(DomainError) as refused:
        authentication.change_own_password(
            session,
            portal(people.alice),
            current_password="sai",
            new_password="ngan",
            policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        )

    assert refused.value.code == "weak_password"
    assert account_of(session, people.alice).failed_login_count == 0


@pytest.mark.parametrize(
    ("length", "accepted"), [(11, False), (12, True), (128, True), (129, False)]
)
def test_a_new_password_has_12_to_128_characters(session, people, frozen_clock, length, accepted):
    """The length is the one the published policy CS-001 states, so the two never disagree."""

    def change():
        return authentication.change_own_password(
            session,
            portal(people.alice),
            current_password=PASSWORD,
            new_password="Qz7" + "k" * (length - 3),
            policy=PolicyEngine(frozen_clock),
            clock=frozen_clock,
        )

    if accepted:
        assert change().status == "ok"
    else:
        with pytest.raises(DomainError, match="12 đến 128"):
            change()


def test_a_rule_can_refuse_a_password_change(session, people, frozen_clock):
    result = authentication.change_own_password(
        session,
        portal(people.alice),
        current_password=PASSWORD,
        new_password="Mat-khau-hoan-toan-moi-3",
        policy=PolicyEngine(frozen_clock, rules=(DenyAuthentication(),)),
        clock=frozen_clock,
    )

    assert result.status == "denied"
    assert account_of(session, people.alice).password_changed_at is None
