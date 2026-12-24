"""Adapters of external systems (INTEGRATION TH-02). They use ``helpdesk.core`` only, and only the
places that assemble a process (worker, cli, server) use them."""

from helpdesk.core.clock import SystemClock
from helpdesk.core.config import IdentityProvider, Settings
from helpdesk.core.directory import DirectoryAdapter
from helpdesk.core.sign_in import SignInProvider
from helpdesk.integrations.keycloak import KeycloakDirectory
from helpdesk.integrations.keycloak_sign_in import KeycloakSignIn


def build_directory(settings: Settings) -> DirectoryAdapter | None:
    """The adapter of the account system the settings select; None when accounts are kept in the
    database of this system. Calls nothing."""
    if settings.identity_provider is IdentityProvider.SIMULATED:
        return None
    return KeycloakDirectory(settings)


def build_sign_in(settings: Settings) -> SignInProvider | None:
    """Who signs people in to the web portal; None when the portal does it itself."""
    if settings.identity_provider is IdentityProvider.SIMULATED:
        return None
    return KeycloakSignIn(settings, SystemClock())
