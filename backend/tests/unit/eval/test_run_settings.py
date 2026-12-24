"""Evaluation runs use the built-in systems whatever .env selects (INTEGRATION_SRS 10.2)."""

from helpdesk.core.config import Settings
from helpdesk_eval.common.agent_configs import agent_config
from helpdesk_eval.common.agent_session import run_settings


def test_a_run_ignores_the_selected_integrations() -> None:
    selected = Settings(
        _env_file=None,  # type: ignore[call-arg]
        db_admin_password="a",
        db_owner_password="b",
        db_app_password="c",
        app_secret_key="k" * 32,
        ticket_desk="glpi",
        glpi_base_url="http://127.0.0.1:8080",
        glpi_client_id="id",
        glpi_client_secret="secret",
        glpi_username="user",
        glpi_password="password",
        identity_provider="keycloak",
        keycloak_base_url="http://127.0.0.1:8081",
        keycloak_realm="realm",
        keycloak_recovery_client_id="r",
        keycloak_recovery_client_secret="rs",
        keycloak_lifecycle_client_id="l",
        keycloak_lifecycle_client_secret="ls",
        keycloak_readonly_client_id="o",
        keycloak_readonly_client_secret="os",
    )

    run = run_settings(selected, "run_abc", agent_config("A1"), "harness", 1.0)

    assert (run.ticket_desk, run.identity_provider) == ("core", "simulated")
