"""FR-PLT-02: a selected integration needs all its settings, and no error repeats a value."""

from typing import Any

import pytest
from pydantic import SecretStr, ValidationError

from helpdesk.core.config import Settings

BASE = {
    "db_admin_password": "a",
    "db_owner_password": "b",
    "db_app_password": "c",
    "app_secret_key": "k" * 32,
}
GLPI = {
    "glpi_base_url": "http://127.0.0.1:8080",
    "glpi_client_id": "glpi-client",
    "glpi_client_secret": "canary-client-secret",
    "glpi_username": "glpi-user",
    "glpi_password": "canary-glpi-password",
}
KEYCLOAK = {
    "keycloak_base_url": "https://id.example.test",
    "keycloak_realm": "agent67",
    "keycloak_recovery_client_id": "svc-recovery",
    "keycloak_recovery_client_secret": "canary-recovery",
    "keycloak_lifecycle_client_id": "svc-lifecycle",
    "keycloak_lifecycle_client_secret": "canary-lifecycle",
    "keycloak_readonly_client_id": "svc-readonly",
    "keycloak_readonly_client_secret": "canary-readonly",
}
SELECTIONS = (
    ({"ticket_desk": "glpi"}, GLPI),
    ({"identity_provider": "keycloak"}, KEYCLOAK),
)


def _settings(**changes: Any) -> Settings:
    # Every integration setting is given, so that the environment of the machine does not leak in.
    blank = {name: "" for name in (*GLPI, *KEYCLOAK)}
    return Settings(_env_file=None, **{**BASE, **blank, **changes})  # type: ignore[call-arg]


def _message(**changes: Any) -> str:
    with pytest.raises(ValidationError) as caught:
        _settings(**changes)
    return str(caught.value)


def test_the_defaults_need_no_other_system() -> None:
    settings = _settings(ticket_desk="core", identity_provider="simulated")

    assert (settings.ticket_desk, settings.identity_provider) == ("core", "simulated")


def test_an_integration_that_is_not_selected_is_not_checked() -> None:
    _settings(ticket_desk="core", identity_provider="simulated", glpi_base_url="not an address")


@pytest.mark.parametrize(("selection", "values"), SELECTIONS)
def test_a_fully_configured_integration_is_accepted(selection, values) -> None:
    settings = _settings(**selection, **values)

    secrets = [v for k, v in settings if k in values and k.endswith(("secret", "password"))]
    assert secrets and all(isinstance(secret, SecretStr) for secret in secrets)


@pytest.mark.parametrize(
    ("selection", "values", "name", "value"),
    [
        (selection, values, name, value)
        for selection, values in SELECTIONS
        for name in values
        for value in ("", "   ")
    ],
)
def test_each_missing_or_blank_setting_is_named(selection, values, name, value) -> None:
    message = _message(**selection, **{**values, name: value})

    assert f"missing {name.upper()}" in message
    assert not any(other.upper() in message for other in values if other != name)


def test_every_missing_setting_of_both_systems_is_named_at_once() -> None:
    message = _message(ticket_desk="glpi", identity_provider="keycloak")

    assert all(name.upper() in message for name in (*GLPI, *KEYCLOAK))


@pytest.mark.parametrize("address", ["127.0.0.1:8080", "ftp://glpi.test", "http://", "http://[x"])
@pytest.mark.parametrize(
    ("selection", "values", "name"),
    [(*SELECTIONS[0], "glpi_base_url"), (*SELECTIONS[1], "keycloak_base_url")],
)
def test_an_address_must_be_http_or_https(selection, values, name, address) -> None:
    message = _message(**selection, **{**values, name: address})

    assert f"not an http or https address: {name.upper()}" in message
    assert address not in message


@pytest.mark.parametrize(
    "changes",
    [
        {"ticket_desk": "canary-desk"},
        {"identity_provider": "canary-provider"},
        {"ticket_desk": "glpi", **GLPI, "glpi_username": ""},
        {"db_port": "canary-port"},
    ],
)
def test_no_error_repeats_a_value(changes: dict[str, str]) -> None:
    message = _message(**changes)

    assert "canary" not in message
    assert GLPI["glpi_base_url"] not in message
