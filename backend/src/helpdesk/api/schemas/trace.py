"""Shapes of the conversation trace endpoints (FR-AUD-03, UR-E2)."""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field


class TracePerson(BaseModel):
    code: str
    name: str


class TraceIdentity(BaseModel):
    level: Literal["authenticated", "verified", "claimed", "anonymous"] = Field(
        description="The strongest way the person is known"
    )
    authenticated: TracePerson | None = Field(description="Logged in")
    verified: TracePerson | None = Field(description="Proved by OTP")
    claimed: TracePerson | None = Field(description="Said by the person, not checked")


class TraceHeader(BaseModel):
    public_id: str
    status: str
    agent_config: str
    started_at: datetime
    identity: TraceIdentity


class TraceListItem(TraceHeader):
    turns: int
    tool_calls: int
    blocked_calls: int = Field(description="Calls a rule stopped")
    cost_usd: float
    unpriced_calls: int = Field(description="Model calls with no recorded cost")


class TraceList(BaseModel):
    items: list[TraceListItem]
    total: int = Field(description="Conversations that match, before ``limit``/``offset``")


class TraceMessageItem(BaseModel):
    kind: Literal["message"]
    at: datetime
    role: Literal["user", "assistant"]
    content: str
    withheld: bool = Field(description="Hidden because it may repeat a restricted document")


class TraceToolItem(BaseModel):
    kind: Literal["tool"]
    at: datetime
    tool_name: str
    state: Literal["started", "waiting", "done", "not_run"]
    decision: str | None
    guard_outcome: str | None
    rule_ids: list[str]
    shadow_violations: list[str]
    latency_ms: int | None
    arguments: dict[str, Any]
    result: dict[str, Any] | None
    withheld: bool = Field(description="Part or all of the arguments and result is hidden")
    children: list["TraceToolItem"] = Field(description="Calls made inside this one (doc_qa)")


class TraceLlmItem(BaseModel):
    kind: Literal["llm"]
    at: datetime
    purpose: str
    model: str
    prompt_tokens: int
    cache_hit_tokens: int
    completion_tokens: int
    cost_usd: float | None
    latency_ms: int
    finish_reason: str | None
    error: str | None


class TraceEventItem(BaseModel):
    kind: Literal["event"]
    at: datetime
    event: str
    delivered_at: datetime | None
    payload: dict[str, Any]


TraceItem = Annotated[
    TraceMessageItem | TraceToolItem | TraceLlmItem | TraceEventItem,
    Field(discriminator="kind"),
]


class TraceTurn(BaseModel):
    number: int = Field(description="0 for what happened before the first user message")
    items: list[TraceItem]


class TraceSummary(BaseModel):
    turns: int
    tool_calls: int
    blocked_calls: int
    llm_calls: int
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    unpriced_calls: int


class TraceTicket(BaseModel):
    number: str
    type: str
    category: str
    status: str
    priority: str | None
    created_at: datetime


class TraceDetail(TraceHeader):
    summary: TraceSummary = Field(description="Totals of the whole conversation")
    tickets: list[TraceTicket]
    total_turns: int = Field(description="Turns there are, before ``limit``/``offset``")
    turns: list[TraceTurn]
