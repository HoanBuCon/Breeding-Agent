"""FR-IDP-13, INTEGRATION_SRS 6: the accounts move only when both sides agree on every person,
and nobody keeps a password across the move."""

from collections.abc import Callable
from typing import Any

import pytest
from external_people_rows import ExternalPeople
from fake_directory import Stored
from people_rows import ALICE_GROUPS
from sqlalchemy import Engine, select, text, update
from typer.testing import CliRunner

from helpdesk import cli
from helpdesk.core.config import IdentityProvider, Settings
from helpdesk.core.db import make_engine, make_session_factory
from helpdesk.core.directory import TemporaryDirectoryError
from helpdesk.core.errors import DomainError
from helpdesk.models.audit import AuditLog
from helpdesk.models.integration import IntegrationState
from helpdesk.models.itsm import Ticket
from helpdesk.models.org import Account, Employee
from helpdesk.services.integration.identity_switch import IdentitySwitch, IdentitySwitchReport

pytestmark = pytest.mark.db

KEYCLOAK, SIMULATED = IdentityProvider.KEYCLOAK, IdentityProvider.SIMULATED


class Switching:
    def __init__(self, company: ExternalPeople, owner: Engine) -> None:
        self.company = company
        self.owner_factory = make_session_factory(owner)

    def to(
        self, target: IdentityProvider, *, demo_password: str | None = None
    ) -> IdentitySwitchReport:
        company = self.company
        company.owner.commit()
        switch = IdentitySwitch(
            company.rc.session_factory,
            self.owner_factory,
            company.clock,
            company.rc.rng,
            company.directory,
            company.policy,
            lambda: None,
            demo_password=demo_password,
        )
        return switch.run(target)

    def provider(self) -> str:
        self.company.owner.rollback()
        return self.company.owner.execute(
            text("SELECT identity_provider FROM integration_state")
        ).scalar_one()

    def switches(self) -> list[dict[str, Any]]:
        self.company.owner.rollback()
        return list(
            self.company.owner.scalars(
                select(AuditLog.details).where(AuditLog.action == "integration.switch_identity")
            )
        )


@pytest.fixture
def switching(company: ExternalPeople, owner_engine: Engine) -> Switching:
    return Switching(company, owner_engine)


def start_here(company: ExternalPeople) -> None:
    """Accounts are kept here and nothing exists over there."""
    company.directory.accounts.clear()
    company.owner.execute(update(IntegrationState).values(identity_provider="simulated"))
    company.owner.commit()


# Going out


def test_everybody_with_an_account_is_loaded_and_compared(
    switching: Switching, company: ExternalPeople
) -> None:
    start_here(company)

    report = switching.to(KEYCLOAK)

    assert report.changed is True
    assert (report.compared, report.differences) == (5, ())
    assert switching.provider() == "keycloak"
    remote = company.directory.accounts[company.account().username]
    assert remote.groups == set(ALICE_GROUPS)
    assert remote.employee_code == company.alice.code
    assert remote.enabled is True
    assert company.newcomer.code not in {
        s.employee_code for s in company.directory.accounts.values()
    }
    assert [row["to"] for row in switching.switches()] == ["keycloak"]


def test_each_one_gets_a_new_temporary_password_or_is_reported(
    switching: Switching, company: ExternalPeople
) -> None:
    start_here(company)

    report = switching.to(KEYCLOAK)

    remote = company.directory.accounts[company.account().username]
    assert company.delivered_passwords() == [remote.password]
    assert remote.must_change_password is True
    assert company.account().must_change_password is True
    assert company.alice.code not in report.without_password
    assert company.people.hr.code in report.without_password


def test_the_demo_password_is_set_for_everybody(
    switching: Switching, company: ExternalPeople
) -> None:
    start_here(company)

    report = switching.to(KEYCLOAK, demo_password="Mau-demo-123456")

    assert {s.password for s in company.directory.accounts.values()} == {"Mau-demo-123456"}
    assert report.without_password == ()
    assert company.delivered_passwords() == []


def test_disabled_and_held_accounts_cannot_sign_in_there(
    switching: Switching, company: ExternalPeople
) -> None:
    start_here(company)
    company.lock_here("security_hold")

    assert switching.to(KEYCLOAK).changed is True

    remote = company.directory.accounts[company.account().username]
    assert remote.enabled is False
    assert company.delivered_passwords() == []


def test_extra_groups_over_there_are_taken_away(
    switching: Switching, company: ExternalPeople
) -> None:
    start_here(company)
    username = company.account().username
    company.directory.accounts[username] = Stored(
        groups={"GRP-KD-ALL"}, employee_code=company.alice.code
    )

    assert switching.to(KEYCLOAK).changed is True

    assert company.directory.accounts[username].groups == set(ALICE_GROUPS)


def test_an_account_of_nobody_here_stops_the_switch(
    switching: Switching, company: ExternalPeople
) -> None:
    start_here(company)
    company.directory.accounts["stranger"] = Stored()
    company.directory.accounts["boss"] = Stored(privileged=True)

    report = switching.to(KEYCLOAK)

    assert report.changed is False
    assert [row.who for row in report.differences] == ["boss", "stranger"]
    assert switching.provider() == "simulated"
    assert switching.switches() == []
    assert company.delivered_passwords() == []


def test_a_person_who_cannot_be_loaded_stops_the_switch(
    switching: Switching, company: ExternalPeople
) -> None:
    start_here(company)
    company.directory.accounts[company.account().username] = Stored(employee_code="NV9999")

    report = switching.to(KEYCLOAK)

    assert report.changed is False
    assert company.alice.code in [row.who for row in report.differences]
    assert switching.provider() == "simulated"


def test_an_unreachable_system_records_nothing(
    switching: Switching, company: ExternalPeople
) -> None:
    start_here(company)
    company.directory.failures["join_groups"] = TemporaryDirectoryError("máy chủ bận")

    with pytest.raises(TemporaryDirectoryError):
        switching.to(KEYCLOAK)

    assert switching.provider() == "simulated"
    company.directory.failures.clear()
    assert switching.to(KEYCLOAK).changed is True


def set_up_by_hand(company: ExternalPeople, groups: set[str]) -> str:
    """Carol is privileged, and an administrator has made her account over there."""
    company.make_privileged(company.people.carol)
    username = company.username_of(company.people.carol)
    company.directory.accounts[username] = Stored(privileged=True, groups=groups, password="x")
    return username


def test_a_privileged_account_is_compared_and_never_written(
    switching: Switching, company: ExternalPeople
) -> None:
    start_here(company)
    username = set_up_by_hand(company, set(company.held(company.people.carol)))

    report = switching.to(KEYCLOAK)

    assert report.changed is True
    assert report.privileged == (company.people.carol.code,)
    assert company.directory.accounts[username].password == "x"
    assert switching.switches()[0]["privileged"] == [company.people.carol.code]


def test_a_privileged_account_that_differs_stops_the_switch(
    switching: Switching, company: ExternalPeople
) -> None:
    start_here(company)
    set_up_by_hand(company, {"GRP-KD-ALL"})

    report = switching.to(KEYCLOAK)

    assert report.changed is False
    assert [row.who for row in report.differences] == [company.people.carol.code]
    assert switching.provider() == "simulated"


def test_someone_privileged_over_there_only_is_not_written_either(
    switching: Switching, company: ExternalPeople
) -> None:
    start_here(company)
    username = company.account().username
    company.directory.accounts[username] = Stored(privileged=True, groups=set(ALICE_GROUPS))

    report = switching.to(KEYCLOAK)

    assert report.changed is True
    assert report.privileged == (company.alice.code,)
    assert company.delivered_passwords() == []


def test_a_pending_change_stops_the_switch(switching: Switching, company: ExternalPeople) -> None:
    company.directory.failures["join_groups"] = TemporaryDirectoryError("máy chủ bận")
    company.transfer()

    with pytest.raises(DomainError) as refused:
        switching.to(SIMULATED)

    assert refused.value.code == "operations_pending"
    assert switching.provider() == "keycloak"


# Coming back


def mirror(company: ExternalPeople) -> None:
    """Over there, everybody is as they are here."""
    for person in (company.alice, company.people.hr):
        assert company.username_of(person) in company.directory.accounts
    company.directory.accounts[company.username_of(company.people.carol)] = Stored()


def test_coming_back_reads_state_and_groups_and_sets_local_passwords(
    switching: Switching, company: ExternalPeople
) -> None:
    mirror(company)
    company.remote.groups.add("GRP-KD-ALL")
    company.directory.accounts[company.username_of(company.people.hr)].enabled = False
    before = company.account().password_hash

    report = switching.to(SIMULATED)

    assert report.changed is True
    assert switching.provider() == "simulated"
    assert "GRP-KD-ALL" in company.held()
    assert company.account(company.people.hr).status == "disabled"
    assert company.account(company.people.hr).password_hash is None
    assert company.account().password_hash not in (None, before)
    assert company.account().must_change_password is True
    assert len(company.delivered_passwords()) == 1
    without = company.owner.scalars(
        select(Account).where(Account.employee_id == company.people.bob.id)
    ).one()
    assert without.password_hash is None
    assert company.people.bob.code in report.without_password


def test_a_group_unknown_here_stops_the_way_back(
    switching: Switching, company: ExternalPeople
) -> None:
    mirror(company)
    company.remote.groups.add("GRP-LA")
    before = company.account().password_hash

    report = switching.to(SIMULATED)

    assert report.changed is False
    assert [row.who for row in report.differences] == [company.alice.code]
    assert switching.provider() == "keycloak"
    assert company.account().password_hash == before


def test_an_account_missing_over_there_stops_the_way_back(
    switching: Switching, company: ExternalPeople
) -> None:
    report = switching.to(SIMULATED)

    assert report.changed is False
    assert company.people.carol.code in [row.who for row in report.differences]
    assert switching.provider() == "keycloak"


# The command


@pytest.fixture
def command(
    test_database: str,
    company: ExternalPeople,
    app_engine: Engine,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[..., Any]:
    values = {
        "DB_NAME": test_database,
        "KEYCLOAK_BASE_URL": "http://keycloak.test",
        "KEYCLOAK_REALM": "lab",
        "KEYCLOAK_RECOVERY_CLIENT_ID": "r",
        "KEYCLOAK_RECOVERY_CLIENT_SECRET": "s",
        "KEYCLOAK_LIFECYCLE_CLIENT_ID": "l",
        "KEYCLOAK_LIFECYCLE_CLIENT_SECRET": "s",
        "KEYCLOAK_READONLY_CLIENT_ID": "o",
        "KEYCLOAK_READONLY_CLIENT_SECRET": "s",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    directory = company.directory
    directory.close = lambda: None  # type: ignore[attr-defined]
    monkeypatch.setattr(cli, "KeycloakDirectory", lambda _settings: directory)
    company.owner.commit()
    app_engine.dispose()

    def run(*arguments: str):
        return CliRunner().invoke(cli.app, ["switch-identity", *arguments])

    return run


def test_the_command_fails_and_names_who_differs(
    switching: Switching, company: ExternalPeople, command
) -> None:
    start_here(company)
    company.directory.accounts["stranger"] = Stored()

    result = command("--to", "keycloak", "--yes")

    assert result.exit_code == 1
    assert "stranger" in result.output
    assert switching.provider() == "simulated"


def test_the_command_refuses_while_the_api_is_connected(
    settings: Settings, test_database: str, switching: Switching, company: ExternalPeople, command
) -> None:
    start_here(company)
    engine = make_engine(settings, database=test_database)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            result = command("--to", "keycloak", "--yes")
    finally:
        engine.dispose()

    assert result.exit_code == 1, result.output
    assert "Dừng API" in result.output
    assert switching.provider() == "simulated"
    assert company.directory.writes == []


def test_coming_back_stops_on_a_leaver_who_can_still_sign_in(
    switching: Switching, company: ExternalPeople
) -> None:
    mirror(company)
    company.owner.execute(
        update(Employee)
        .where(Employee.id == company.alice.id)
        .values(employment_status="terminated")
    )

    report = switching.to(SIMULATED)

    assert company.alice.code in [row.who for row in report.differences]
    assert report.changed is False


@pytest.mark.parametrize(
    ("ticket_status", "stopped"), [("in_progress", True), ("cancelled", False)]
)
def test_a_change_waiting_to_be_made_by_hand_stops_the_switch(
    switching: Switching, company: ExternalPeople, ticket_status: str, stopped: bool
) -> None:
    mirror(company)
    company.make_privileged(company.alice)
    company.lock_here("failed_logins")
    number = company.admin_unlock().ticket_number
    company.owner.execute(
        update(Ticket).where(Ticket.number == number).values(status=ticket_status)
    )

    if stopped:
        with pytest.raises(DomainError) as refused:
            switching.to(SIMULATED)
        assert refused.value.code == "operations_pending"
    else:
        assert switching.to(SIMULATED).changed is True
