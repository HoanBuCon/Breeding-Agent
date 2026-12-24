"""The tool catalogue of the agent: every group in one fixed order.

The order is part of the prompt the provider caches (section 7), so it must not depend on
import order or on a set.
"""

from helpdesk.gateway.tools.access import ACCESS_TOOLS
from helpdesk.gateway.tools.account import ACCOUNT_TOOLS
from helpdesk.gateway.tools.catalog import CATALOG_TOOLS
from helpdesk.gateway.tools.directory import DIRECTORY_TOOLS
from helpdesk.gateway.tools.documents import DOCUMENT_TOOLS
from helpdesk.gateway.tools.identity import IDENTITY_TOOLS
from helpdesk.gateway.tools.intake import INTAKE_TOOLS
from helpdesk.gateway.tools.registry import ToolRegistry
from helpdesk.gateway.tools.tickets import TICKET_TOOLS


def build_registry() -> ToolRegistry:
    return ToolRegistry(
        [
            *IDENTITY_TOOLS,
            *ACCOUNT_TOOLS,
            *ACCESS_TOOLS,
            *CATALOG_TOOLS,
            *TICKET_TOOLS,
            *INTAKE_TOOLS,
            *DIRECTORY_TOOLS,
            *DOCUMENT_TOOLS,
        ]
    )
