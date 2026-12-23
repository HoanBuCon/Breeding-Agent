"""Adapters of external systems (INTEGRATION TH-02). They use ``helpdesk.core`` only, and only the
places that assemble a process (worker, cli, server) use them."""

from helpdesk.core.config import IdentityProvider, Settings
from helpdesk.core.directory import DirectoryAdapter
from helpdesk.integrations.keycloak import KeycloakDirectory


def build_directory(settings: Settings) -> DirectoryAdapter | None:
    """The adapter of the account system the settings select; None when accounts are kept in the
    database of this system. Calls nothing."""
    if settings.identity_provider is IdentityProvider.SIMULATED:
        return None
    return KeycloakDirectory(settings)
