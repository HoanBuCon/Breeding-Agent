"""Conditional edges of the main graph (AGENT_AND_POLICY section 6). Pure functions of the state."""

from typing import Literal

from langchain_core.messages import AIMessage

from agent67.llm.convert import to_chat_message
from agent67.state import MAX_INPUT_TOKENS, MAX_LLM_STEPS, AgentState
from helpdesk.contract.tools import OTP_INPUT

AfterAgent = Literal["gateway", "finalize", "handoff"]
AfterGateway = Literal["await_otp", "agent", "handoff"]
AfterFinalize = Literal["agent", "__end__"]


def _requests_tools(state: AgentState) -> bool:
    last = state["messages"][-1]
    return isinstance(last, AIMessage) and bool(to_chat_message(last).tool_calls)


def tokens_exhausted(state: AgentState) -> bool:
    return state.get("tokens_in", 0) >= MAX_INPUT_TOKENS


def steps_exhausted(state: AgentState) -> bool:
    return state.get("llm_steps", 0) >= MAX_LLM_STEPS


def after_agent(state: AgentState) -> AfterAgent:
    """Tools that cannot be followed by another LLM step are not run: nobody could explain
    their result, so the turn goes to a human instead."""
    if not _requests_tools(state):
        return "finalize"
    if steps_exhausted(state) or tokens_exhausted(state):
        return "handoff"
    return "gateway"


def after_gateway(state: AgentState) -> AfterGateway:
    """An OTP prompt wins over every budget: a code was already sent. A skipped document lookup
    is not here: the agent answers with the evidence it has (FR-AGT-09)."""
    if state.get("pending_ui") == OTP_INPUT:
        return "await_otp"
    if state.get("write_skipped") or steps_exhausted(state) or tokens_exhausted(state):
        return "handoff"
    return "agent"


def after_finalize(state: AgentState) -> AfterFinalize:
    """``reply`` stays empty only when finalize sent the answer back for a citation fix."""
    return "__end__" if state.get("reply") is not None else "agent"
