"""Tying an account of the external system to an employee at sign-in (FR-IDP-08)."""

from dataclasses import replace

import pytest
from external_rows import External
from fake_sign_in import identity_of
from sqlalchemy import select

from helpdesk.core.sign_in import ExternalIdentity
from helpdesk.models.audit import AuditLog
from helpdesk.models.enums import EmploymentStatus
from helpdesk.policy.context import ActionContext
from helpdesk.services.integration import portal_login


def sign_in(
    external: External,
    subject: str = "sub-1",
    identity: ExternalIdentity | None = None,
    holders: set[str] | None = None,
) -> portal_login.PortalLogin:
    with external.rc.session_factory() as session:
        result = portal_login.sign_in(
            session,
            ActionContext(channel="portal"),
            subject=subject,
            identity=identity or identity_of(external.alice.code),
            holders=frozenset({subject} if holders is None else holders),
            read_at=external.clock.now(),
            operations=external.operations,
            policy=external.policy,
            clock=external.clock,
        )
        session.commit()
    return result


def last_reason(external: External) -> str:
    query = select(AuditLog).where(AuditLog.action == "auth.login").order_by(AuditLog.id.desc())
    external.owner.expire_all()
    return external.owner.scalars(query).all()[0].details["result"]


def test_the_first_sign_in_ties_the_account_and_later_ones_must_match_both(
    external: External,
) -> None:
    assert sign_in(external).status == "ok"
    assert external.account().external_subject == "sub-1"

    assert sign_in(external, "sub-2").status == "not_linked"

    assert last_reason(external) == "subject_mismatch"
    assert external.account().external_subject == "sub-1"


def test_an_account_already_tied_does_not_move_to_another_employee_code(
    external: External,
) -> None:
    sign_in(external)

    result = sign_in(external, identity=identity_of(external.world.bob.code))

    assert result.status == "not_linked"
    assert last_reason(external) == "subject_tied_to_another"


@pytest.mark.parametrize(
    ("codes", "holders", "reason"),
    [
        ((), None, "no_single_employee_code"),
        (("NV9999",), None, "unknown_employee_code"),
        (None, {"sub-1", "sub-2"}, "duplicate_employee_code"),
    ],
)
def test_an_unclear_employee_code_ties_nothing(
    external: External, codes, holders, reason: str
) -> None:
    identity = identity_of(*codes) if codes is not None else None

    assert sign_in(external, identity=identity, holders=holders).status == "not_linked"

    assert last_reason(external) == reason
    assert external.account().external_subject is None


@pytest.mark.parametrize("state", ["disabled_there", "left_the_company"])
def test_who_may_not_work_does_not_get_in(external: External, state: str) -> None:
    identity = identity_of(external.alice.code)
    if state == "disabled_there":
        identity = replace(identity, account=replace(identity.account, enabled=False))
    else:
        external.owner.merge(external.alice).employment_status = EmploymentStatus.TERMINATED.value
        external.owner.commit()

    assert sign_in(external, identity=identity).status == "disabled"
    assert external.account().external_subject is None


def test_another_user_name_over_there_is_refused_but_its_case_does_not_matter(
    external: External,
) -> None:
    code = external.alice.code

    renamed = sign_in(external, identity=identity_of(code, username="someone.else"))

    assert renamed.status == "not_linked"
    assert last_reason(external) == "username_mismatch"
    assert external.account().external_subject is None
    assert sign_in(external, identity=identity_of(code, username=code.upper())).status == "ok"


def unlink(external: External, ctx: ActionContext) -> str:
    with external.rc.session_factory() as session:
        result = portal_login.unlink(
            session, ctx, external.alice.code, policy=external.policy, clock=external.clock
        )
        session.commit()
    return result.decision.outcome


def test_only_the_system_unlinks_and_the_next_sign_in_ties_the_new_account(
    external: External,
) -> None:
    sign_in(external)
    admin = ActionContext(
        channel="portal", actor_employee_id=external.world.bob.id, role="it_admin"
    )

    assert unlink(external, admin) == "denied"
    assert external.account().external_subject == "sub-1"
    assert unlink(external, ActionContext(channel="system")) == "allow"
    assert external.account().external_subject is None
    assert sign_in(external, "sub-2").status == "ok"

    external.owner.expire_all()
    rows = external.owner.scalars(
        select(AuditLog)
        .where(AuditLog.action == "integration.unlink_identity")
        .order_by(AuditLog.id)
    ).all()
    assert [row.outcome for row in rows] == ["denied", "success"]
