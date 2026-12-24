"""What a run of the main graph is given besides its state. Never written to the checkpoint."""

from dataclasses import dataclass

from helpdesk.contract.agent_client import Turn
from helpdesk.core.run_context import AgentRunContext


@dataclass(frozen=True)
class GraphContext:
    rc: AgentRunContext
    turn: Turn
