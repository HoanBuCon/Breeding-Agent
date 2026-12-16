"""The tool catalogue of the agent: every group in one fixed order.

The order is part of the prompt the provider caches (section 7), so it must not depend on
import order or on a set.
"""

from helpdesk.agent.doc_qa import DocQa
from helpdesk.agent.tools.access import ACCESS_TOOLS
from helpdesk.agent.tools.account import ACCOUNT_TOOLS
from helpdesk.agent.tools.catalog import CATALOG_TOOLS
from helpdesk.agent.tools.directory import DIRECTORY_TOOLS
from helpdesk.agent.tools.documents import build_consult_documents_tool
from helpdesk.agent.tools.identity import IDENTITY_TOOLS
from helpdesk.agent.tools.intake import INTAKE_TOOLS
from helpdesk.agent.tools.registry import ToolRegistry
from helpdesk.agent.tools.tickets import TICKET_TOOLS


def build_registry(doc_qa: DocQa | None = None) -> ToolRegistry:
    """All tools. ``consult_documents`` is added when a document subgraph is given; without
    one (no knowledge base loaded) the agent simply has no such tool."""
    registry = ToolRegistry(
        [
            *IDENTITY_TOOLS,
            *ACCOUNT_TOOLS,
            *ACCESS_TOOLS,
            *CATALOG_TOOLS,
            *TICKET_TOOLS,
            *INTAKE_TOOLS,
            *DIRECTORY_TOOLS,
        ]
    )
    if doc_qa is not None:
        registry.register(build_consult_documents_tool(doc_qa))
    return registry
