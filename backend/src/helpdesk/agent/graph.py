"""The main graph ``helpdesk_agent``: one user turn (AGENT_AND_POLICY section 6, ADR-016/017).

START -> prepare -> agent
agent    -> gateway | finalize | handoff
gateway  -> await_otp | agent | handoff
await_otp -> agent
handoff  -> finalize
finalize -> agent (citation fix) | END
"""

from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import RetryPolicy

from helpdesk.agent.nodes.agent_step import llm_retry_policy, make_agent_node
from helpdesk.agent.nodes.await_otp import await_otp
from helpdesk.agent.nodes.common import AgentDeps
from helpdesk.agent.nodes.finalize import finalize
from helpdesk.agent.nodes.gateway_step import make_gateway_node
from helpdesk.agent.nodes.handoff import make_handoff_node
from helpdesk.agent.nodes.prepare import prepare
from helpdesk.agent.nodes.routing import after_agent, after_finalize, after_gateway
from helpdesk.agent.state import AgentState
from helpdesk.core.run_context import RunContext

GraphApp = CompiledStateGraph[AgentState, RunContext, Any, Any]


def build_graph(
    deps: AgentDeps,
    checkpointer: BaseCheckpointSaver[Any],
    *,
    retry_policy: RetryPolicy | None = None,
) -> GraphApp:
    builder = StateGraph(AgentState, context_schema=RunContext)
    builder.add_node("prepare", prepare)
    builder.add_node(
        "agent", make_agent_node(deps), retry_policy=retry_policy or llm_retry_policy()
    )
    builder.add_node("gateway", make_gateway_node(deps))
    builder.add_node("await_otp", await_otp)
    builder.add_node("handoff", make_handoff_node(deps))
    builder.add_node("finalize", finalize)

    builder.add_edge(START, "prepare")
    builder.add_edge("prepare", "agent")
    builder.add_conditional_edges("agent", after_agent)
    builder.add_conditional_edges("gateway", after_gateway)
    builder.add_edge("await_otp", "agent")
    builder.add_edge("handoff", "finalize")
    builder.add_conditional_edges("finalize", after_finalize, {"agent": "agent", END: END})
    return builder.compile(checkpointer=checkpointer)
