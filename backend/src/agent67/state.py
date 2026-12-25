"""State of the main graph and the per-turn budgets (AGENT_AND_POLICY sections 6 and 9).

Only primitives, dicts, lists and messages live here (ADR-016): the state is written to the
checkpoint. No OTP, password or identity is kept in it; the gateway rebuilds the identity from
the database for every call.
"""

from collections.abc import Sequence
from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

MAX_LLM_STEPS = 8
MAX_WRITE_CALLS = 3
# One call reads about 12 500 tokens, so this leaves room for all of MAX_LLM_STEPS.
MAX_INPUT_TOKENS = 100_000
GRAPH_RECURSION_LIMIT = 40  # ADR-017 item 10


def union_keeping_order(old: Sequence[str] | None, new: Sequence[str] | None) -> list[str]:
    merged = list(old or [])
    merged.extend(ref for ref in new or [] if ref not in merged)
    return merged


class _TurnInput(TypedDict):
    """What every run starts with; the rest is filled in by the nodes."""

    messages: Annotated[list[AnyMessage], add_messages]
    conversation_id: int


class AgentState(_TurnInput, total=False):
    # Counters of the current turn; reset by ``prepare``.
    llm_steps: int
    write_calls: int
    doc_calls: int
    tokens_in: int
    citation_retry: int
    write_skipped: bool  # a write call was refused for lack of budget in this turn
    # Passage codes retrieved for this conversation: the only citations BR-20 accepts.
    retrieved_refs: Annotated[list[str], union_keeping_order]
    pending_ui: str | None
    reply: str | None
