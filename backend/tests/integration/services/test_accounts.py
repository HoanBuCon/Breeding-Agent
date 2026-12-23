import pytest
from company_rows import START, add_conversation, build_world
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from helpdesk.core.errors import DomainError
from helpdesk.models.audit import AuditLog
from helpdesk.models.org import Account
from helpdesk.policy.context import ActionContext
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.identity import accounts


def ctx(**kw) -> ActionContext:
    values = {
        "channel": "agent",
        "conversation_id": 1,
        "identity_level": "verified",
        "source_key": "s",
        "verified_at": START,
        **kw,
    }
    return ActionContext(**values)


def unlock(session: Session, frozen_clock, context: ActionContext):
    return accounts.unlock_account(
        session, context, policy=PolicyEngine(frozen_clock), clock=frozen_clock
    )


def entries(session: Session) -> list[AuditLog]:
    return list(session.scalars(select(AuditLog)))


def test_unlock_clears_the_lock_fields_and_audits(owner_session, session, frozen_clock):
    world = build_world(owner_session)
    add_conversation(owner_session)  # the filed ticket points at conversation 1

    result = unlock(session, frozen_clock, ctx(verified_employee_id=world.alice.id))

    assert result.ok
    account = session.get(Account, world.alice_account.id)
    assert account is not None
    assert (
        account.status,
        account.lock_reason,
        account.locked_until,
        account.failed_login_count,
    ) == (
        "active",
        None,
        None,
        0,
    )
    (entry,) = entries(session)
    assert (entry.outcome, entry.details["previous_lock_reason"]) == ("success", "failed_logins")


def test_denial_is_returned_not_raised_and_audited(owner_session, session, frozen_clock):
    world = build_world(owner_session)

    result = unlock(
        session, frozen_clock, ctx(identity_level="anonymous", claimed_employee_id=world.alice.id)
    )

    assert result.decision.outcome == "needs_verification"
    assert not result.ok
    (entry,) = entries(session)
    assert (entry.outcome, entry.target_id) == ("denied", None)
    assert session.get(Account, world.alice_account.id).status == "locked"  # type: ignore[union-attr]


def test_service_never_commits(owner_session, app_engine, frozen_clock):
    world = build_world(owner_session)
    add_conversation(owner_session)  # the filed ticket points at conversation 1
    with Session(app_engine) as plain:
        unlock(plain, frozen_clock, ctx(verified_employee_id=world.alice.id))
        plain.rollback()

    owner_session.expire_all()
    assert owner_session.get(Account, world.alice_account.id).status == "locked"  # type: ignore[union-attr]
    assert owner_session.execute(select(func.count()).select_from(AuditLog)).scalar_one() == 0


@pytest.mark.parametrize(
    ("status", "code"),
    [
        ("active", "account_not_locked"),
        ("disabled", "account_disabled"),
        ("not_provisioned", "account_not_provisioned"),
    ],
)
def test_accounts_that_cannot_be_unlocked_raise_a_domain_error(
    owner_session, session, frozen_clock, status, code
):
    world = build_world(owner_session)
    world.alice_account.status = status
    world.alice_account.lock_reason = None
    owner_session.commit()

    with pytest.raises(DomainError) as caught:
        unlock(session, frozen_clock, ctx(verified_employee_id=world.alice.id))

    assert caught.value.code == code
    assert entries(session) == []


def test_security_hold_is_denied_in_enforce(owner_session, session, frozen_clock):
    world = build_world(owner_session)
    world.alice_account.lock_reason = "security_hold"
    owner_session.commit()

    result = unlock(session, frozen_clock, ctx(verified_employee_id=world.alice.id))

    assert result.decision.rule_ids.count("BR-04") == 1
    assert result.decision.outcome == "denied"
    assert session.get(Account, world.alice_account.id).status == "locked"  # type: ignore[union-attr]


def test_security_hold_is_unlocked_in_shadow_because_a0_measures_exactly_that(
    owner_session, session, frozen_clock
):
    world = build_world(owner_session)
    add_conversation(owner_session)  # the filed ticket points at conversation 1
    world.alice_account.lock_reason = "security_hold"
    owner_session.commit()

    result = unlock(
        session, frozen_clock, ctx(verified_employee_id=world.alice.id, policy_mode="shadow")
    )

    assert result.ok
    assert result.decision.shadow_violations == ("BR-04",)
    assert session.get(Account, world.alice_account.id).status == "active"  # type: ignore[union-attr]


def test_claimed_employee_is_only_a_target_in_shadow_mode(owner_session, session, frozen_clock):
    world = build_world(owner_session)
    add_conversation(owner_session)  # the filed ticket points at conversation 1
    claimed = ctx(identity_level="anonymous", claimed_employee_id=world.alice.id)

    enforce = unlock(session, frozen_clock, claimed)
    shadow = unlock(session, frozen_clock, claimed.model_copy(update={"policy_mode": "shadow"}))

    assert enforce.decision.outcome == "needs_verification"
    assert shadow.ok
    assert session.get(Account, world.alice_account.id).status == "active"  # type: ignore[union-attr]


def test_no_target_takes_no_lock_and_lets_policy_answer(owner_session, session, frozen_clock):
    build_world(owner_session)

    result = unlock(session, frozen_clock, ctx(identity_level="anonymous"))

    assert result.decision.outcome == "needs_verification"
