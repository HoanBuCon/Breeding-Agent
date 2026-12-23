"""Building blocks for graph and runtime tests: scripted LLM, small tools, a ready deps object."""

from collections.abc import Callable, Iterable
from dataclasses import replace
from typing import Any

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command, RetryPolicy
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from helpdesk.agent.gateway import ToolGateway
from helpdesk.agent.graph import GraphApp, build_graph
from helpdesk.agent.llm.fake import FAKE_MODEL, FakeProvider, Step
from helpdesk.agent.llm.metering import MeteredProvider
from helpdesk.agent.llm.pricing import PriceTable
from helpdesk.agent.nodes.common import AgentDeps
from helpdesk.agent.prompts import load_system_prompt
from helpdesk.agent.runtime import AgentRuntime, build_runtime, metered_provider
from helpdesk.agent.state import GRAPH_RECURSION_LIMIT, OTP_INPUT
from helpdesk.agent.tools.registry import Access, ToolEnv, ToolOutcome, ToolRegistry, ToolSpec
from helpdesk.core.run_context import RunContext
from helpdesk.models.conversations import Conversation, LlmCall, Message
from helpdesk.policy.engine import PolicyEngine

PRICES = PriceTable.from_dict(
    {FAKE_MODEL: {"input_hit": 0, "input_miss": 1.0, "output": 2.0, "effective_date": "2026-12-01"}}
)
FAST_RETRY = RetryPolicy(
    max_attempts=3,
    initial_interval=0.001,
    jitter=False,
    retry_on=lambda exc: getattr(exc, "retryable", False) is True,
)


def config_of(conversation: Conversation) -> dict[str, Any]:
    return {
        "configurable": {"thread_id": conversation.public_id},
        "recursion_limit": GRAPH_RECURSION_LIMIT,
    }


def turn(graph: GraphApp, rc: RunContext, conversation: Conversation, text: str) -> dict[str, Any]:
    return graph.invoke(
        {"messages": [HumanMessage(text)], "conversation_id": conversation.id},
        config_of(conversation),  # type: ignore[arg-type]
        context=rc,
        durability="sync",
    )


def resume(
    graph: GraphApp, rc: RunContext, conversation: Conversation, value: dict[str, Any]
) -> dict[str, Any]:
    return graph.invoke(
        Command(resume=value),
        config_of(conversation),  # type: ignore[arg-type]
        context=rc,
        durability="sync",
    )


def stored_messages(owner_session: Session, conversation: Conversation) -> list[Message]:
    owner_session.expire_all()
    return list(
        owner_session.scalars(
            select(Message).where(Message.conversation_id == conversation.id).order_by(Message.id)
        )
    )


def llm_call_rows(owner_session: Session) -> list[LlmCall]:
    owner_session.expire_all()
    return list(owner_session.scalars(select(LlmCall).order_by(LlmCall.id)))


class TextArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = ""


class NoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Counter:
    def __init__(self) -> None:
        self.runs: dict[str, int] = {}

    def hit(self, name: str) -> None:
        self.runs[name] = self.runs.get(name, 0) + 1

    def count(self, name: str) -> int:
        return self.runs.get(name, 0)


def tool(
    name: str,
    counter: Counter,
    *,
    access: Access = "read",
    outcome: Callable[[ToolEnv, TextArgs], ToolOutcome] | None = None,
) -> ToolSpec:
    def handler(env: ToolEnv, args: TextArgs) -> ToolOutcome:
        counter.hit(name)
        if outcome is not None:
            return outcome(env, args)
        return ToolOutcome("ok", {"echo": args.text})

    return ToolSpec(
        name=name,
        description=f"Test tool {name}",
        args_model=TextArgs,
        handler=handler,
        access=access,
        required_identity="anon",
    )


def otp_tool(counter: Counter) -> ToolSpec:
    """Stands in for start_identity_verification: asks for the OTP box without sending a code."""
    return tool(
        "start_identity_verification",
        counter,
        access="write",
        outcome=lambda env, args: ToolOutcome("ok", {"sent": True}, ui_action=OTP_INPUT),
    )


def lookup_tool(counter: Counter, refs: Iterable[str] = (), prompt_tokens: int = 0) -> ToolSpec:
    retrieved = [{"ref": ref, "score": 1.0} for ref in refs]
    spec = tool(
        "consult_documents",
        counter,
        outcome=lambda env, args: ToolOutcome(
            "ok", {"retrieved": retrieved, "draft_answer": "nháp"}, prompt_tokens=prompt_tokens
        ),
    )
    return replace(spec, retrieves_documents=True)


def make_deps(
    rc: RunContext,
    script: Iterable[Step],
    tools: Iterable[ToolSpec],
    *,
    budget_usd: float = 100.0,
) -> tuple[AgentDeps, FakeProvider]:
    fake = FakeProvider(script)
    registry = ToolRegistry(tools)
    policy = PolicyEngine(rc.clock)
    metered = MeteredProvider(
        fake,
        session_factory=rc.session_factory,
        clock=rc.clock,
        prices=PRICES,
        model=FAKE_MODEL,
        thinking=False,
        daily_budget_usd=budget_usd,
    )
    deps = AgentDeps(
        metered, registry, ToolGateway(rc, registry, policy), policy, load_system_prompt()
    )
    return deps, fake


def make_graph(
    rc: RunContext,
    script: Iterable[Step],
    tools: Iterable[ToolSpec],
    *,
    saver: Any = None,
    budget_usd: float = 100.0,
) -> tuple[GraphApp, FakeProvider]:
    deps, fake = make_deps(rc, script, tools, budget_usd=budget_usd)
    return build_graph(deps, saver or InMemorySaver(), retry_policy=FAST_RETRY), fake


def make_runtime(
    rc: RunContext,
    script: Iterable[Step],
    tools: Iterable[ToolSpec],
    *,
    saver: Any = None,
    budget_usd: float = 100.0,
) -> tuple[AgentRuntime, FakeProvider]:
    """A runtime over a scripted model. ``rc.settings.llm_model`` must be the fake model."""
    fake = FakeProvider(script)
    settings = rc.settings.model_copy(update={"llm_daily_budget_usd": budget_usd})
    budgeted = replace(rc, settings=settings)
    runtime = build_runtime(
        budgeted,
        metered=metered_provider(budgeted, fake, PRICES),
        registry=ToolRegistry(tools),
        checkpointer=saver or InMemorySaver(),
        retry_policy=FAST_RETRY,
    )
    return runtime, fake
