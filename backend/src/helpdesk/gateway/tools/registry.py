"""Tool specifications and the registry the gateway executes from (ADR-006, ADR-017)."""

import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from helpdesk.contract.tools import Access, ToolInfo, ToolSchema
from helpdesk.core.clock import Clock
from helpdesk.core.config import Settings
from helpdesk.core.rng import Rng
from helpdesk.policy.context import ActionContext
from helpdesk.policy.decision import Decision
from helpdesk.policy.engine import PolicyEngine
from helpdesk.services.result import PendingChange, RefreshCopy

RequiredIdentity = Literal["anon", "otp", "login"]

_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}")
# A tool must never take WHO is asking as a parameter (ADR-006): the identity comes from the
# server-built ActionContext. Anything that smells like one is refused at registration.
_IDENTITY_PARAM = re.compile(
    r"employee|requester|verified|actor|identity|user_?id|account|username|on_behalf"
    r"|acting_as|impersonat|claimed|login",
    re.IGNORECASE,
)


# No docstring on purpose: it would go into the schema the model reads.
class NoArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


@dataclass(frozen=True, slots=True)
class ToolEnv:
    """What a handler gets. The session belongs to the gateway, which commits or rolls back."""

    session: Session
    ctx: ActionContext
    policy: PolicyEngine
    clock: Clock
    rng: Rng
    settings: Settings
    # Set when accounts live in an external system: handlers pass it to the service
    external: RefreshCopy | None = None


@dataclass(frozen=True, slots=True)
class ToolOutcome:
    """A handler's answer. ``decision`` is None for tools that do not go through the policy.

    ``prompt_tokens`` is the LLM input the handler itself spent (the doc_qa subgraph), so that it
    counts against the turn's token budget (ADR-017 item 10).

    ``trace`` is recorded in ``tool_invocations.result`` and never shown to the model: it would
    stay in the conversation history and cost tokens on every later step.

    ``pending`` is a change the rules allowed that an external system still has to make.
    """

    status: str
    data: dict[str, Any] = field(default_factory=dict)
    decision: Decision | None = None
    ui_action: str | None = None
    prompt_tokens: int = 0
    trace: dict[str, Any] = field(default_factory=dict)
    pending: PendingChange | None = None


Handler = Callable[[ToolEnv, Any], ToolOutcome]
NaturalKey = Callable[[ActionContext, Any], str | None]
AccountOf = Callable[[ActionContext], int | None]


@dataclass(frozen=True, slots=True)
class ToolSpec:
    name: str
    description: str  # Vietnamese: the LLM reads it
    args_model: type[BaseModel]
    # None: the lookup runs in Agent 67 (only for ``retrieves_documents``)
    handler: Handler | None
    access: Access
    required_identity: RequiredIdentity
    natural_key: NaturalKey | None = None
    # Its ``data.retrieved`` refs may be cited (BR-20), and calls share a per-turn allowance
    retrieves_documents: bool = False
    # Parameters that name the TARGET of the action, not the requester (ADR-006 exceptions)
    allowed_identity_params: frozenset[str] = frozenset()
    # Whose external account must be read before this tool decides; None when the tool never
    # depends on the external account system
    account_of: AccountOf | None = None


def _property_names(schema: Any) -> Iterator[str]:
    if isinstance(schema, dict):
        for key, value in schema.items():
            if key == "properties" and isinstance(value, dict):
                yield from value
            yield from _property_names(value)
    elif isinstance(schema, list):
        for item in schema:
            yield from _property_names(item)


def _check(spec: ToolSpec) -> dict[str, Any]:
    if not _NAME.fullmatch(spec.name):
        raise ValueError(f"invalid tool name {spec.name!r}")
    if spec.args_model.model_config.get("extra") != "forbid":
        raise ValueError(f"{spec.name}: args model must set extra='forbid'")
    if spec.natural_key is not None and spec.access != "write":
        raise ValueError(f"{spec.name}: only write tools have a natural key")
    if spec.handler is None and not spec.retrieves_documents:
        raise ValueError(f"{spec.name}: only a document lookup has no handler")
    schema = spec.args_model.model_json_schema()
    for name in _property_names(schema):
        if _IDENTITY_PARAM.search(name) and name not in spec.allowed_identity_params:
            raise ValueError(f"{spec.name}: parameter {name!r} looks like a requester identity")
    return schema


class ToolRegistry:
    """Unique names, registration order kept so the schema list sent to the LLM is stable."""

    def __init__(self, specs: Iterable[ToolSpec] = ()) -> None:
        self._specs: dict[str, ToolSpec] = {}
        self._schemas: dict[str, ToolSchema] = {}
        for spec in specs:
            self.register(spec)

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._specs:
            raise ValueError(f"tool {spec.name!r} is already registered")
        schema = _check(spec)
        schema.pop("title", None)
        self._specs[spec.name] = spec
        self._schemas[spec.name] = ToolSchema(spec.name, spec.description, schema)

    def get(self, name: str) -> ToolSpec | None:
        return self._specs.get(name)

    def names(self) -> tuple[str, ...]:
        return tuple(self._specs)

    def schemas(self) -> list[ToolSchema]:
        return list(self._schemas.values())

    def catalogue(self) -> tuple[ToolInfo, ...]:
        return tuple(
            ToolInfo(self._schemas[name], spec.access, spec.retrieves_documents)
            for name, spec in self._specs.items()
        )

    def __len__(self) -> int:
        return len(self._specs)
