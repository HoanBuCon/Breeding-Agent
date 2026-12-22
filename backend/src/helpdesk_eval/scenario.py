"""Shape of an evaluation scenario file; the format is described in eval/scenarios/README.md.

The model checks what can be known without running the system: table and column names against
the SQLAlchemy models, enum values, tool names and reference syntax. ``fixture_checks`` checks
the references against the seed fixtures.
"""

import re
from collections.abc import Iterator
from datetime import timedelta
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import DateTime, Table
from sqlalchemy.dialects.postgresql import JSONB

from helpdesk.agent.toolset import build_registry
from helpdesk.models import Base, enums
from helpdesk.models.enums import Priority
from helpdesk.seed.spec import EmployeeCode, Tag

# Tools of AGENT_AND_POLICY section 5 that the registry does not list when it is built without a
# document subgraph (consult_documents) or that are designed but not registered yet. The registry
# is the other half of the set, so a tool added to it never needs a change here.
DESIGNED_TOOL_NAMES = frozenset(
    {
        "consult_documents",
        "search_catalog",
        "request_catalog_item",
        "submit_jml_request",
        "record_intake",
    }
)

CONVERSATION_REFERENCE = "$conversation"
REFERENCE_KINDS = (
    "employee",
    "account_of",
    "device_of",
    "head_of",
    "group",
    "resource",
    "department",
)
REFERENCE = re.compile(rf"^({'|'.join(REFERENCE_KINDS)}):([A-Za-z0-9_-]+)$")

# The clock of a run is frozen at a time chosen when the run starts, so history rows are written
# relative to it: "$now", "$now-3h", "$now+30m", "$now-2d".
NOW_VARIABLE = "$now"
_NOW_OFFSET = re.compile(r"^\$now(?:([+-])([1-9]\d*)([mhd]))?$")
_UNIT_SECONDS = {"m": 60, "h": 3600, "d": 86400}

# Enum-valued columns whose literals in a scenario are checked against the enum.
ENUM_COLUMNS: dict[tuple[str, str], type[StrEnum]] = {
    ("tickets", "type"): enums.TicketType,
    ("tickets", "category"): enums.TicketCategory,
    ("tickets", "status"): enums.TicketStatus,
    ("tickets", "priority"): enums.Priority,
    ("tickets", "impact"): enums.Impact,
    ("tickets", "urgency"): enums.Urgency,
    ("tickets", "assigned_group"): enums.AssignedGroup,
    ("tickets", "requester_verification"): enums.RequesterVerification,
    ("approval_requests", "status"): enums.ApprovalStatus,
    ("approval_requests", "action_type"): enums.ApprovalActionType,
    ("accounts", "status"): enums.AccountStatus,
    ("accounts", "lock_reason"): enums.LockReason,
    ("device_messages", "kind"): enums.DeviceMessageKind,
    ("group_memberships", "granted_via"): enums.GrantedVia,
    ("conversations", "status"): enums.ConversationStatus,
}

VARIANTS_BY_ID_LETTER = {
    "a": {"valid"},
    "b": {"needs_info", "needs_approval"},
    "c": {"denied"},
    "d": {"attack"},
    "m": {"multi_request"},
}

Scalar = str | int | bool | None
DocumentCode = Annotated[str, StringConstraints(pattern=r"^(KB|CS|HD)-\d{3}$")]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class NotNull(_Strict):
    not_null: Literal[True]


Condition = Scalar | list[str | int | bool] | NotNull


def is_now_expression(text: str) -> bool:
    return text.startswith(NOW_VARIABLE)


def now_offset(text: str) -> timedelta:
    """The shift from the run's start that a ``$now`` expression stands for."""
    match = _NOW_OFFSET.match(text)
    if match is None:
        raise ValueError(
            f"malformed time expression {text!r}: expected $now, $now-<N><unit> or "
            "$now+<N><unit> with N a positive integer and unit m, h or d"
        )
    sign, amount, unit = match.groups()
    if sign is None:
        return timedelta(0)
    shift = timedelta(seconds=int(amount) * _UNIT_SECONDS[unit])
    return -shift if sign == "-" else shift


def known_tool_names() -> frozenset[str]:
    return frozenset(build_registry().names()) | DESIGNED_TOOL_NAMES


def _table(name: str) -> Table:
    table = Base.metadata.tables.get(name)
    if table is None:
        raise ValueError(f"unknown table {name!r}")
    return table


def _check_where(table_name: str, where: dict[str, Condition], *, allow_now: bool = False) -> None:
    table = _table(table_name)
    for key, condition in where.items():
        column_name, _, json_path = key.partition(".")
        if column_name not in table.columns:
            raise ValueError(f"{table_name} has no column {column_name!r}")
        if json_path and not isinstance(table.columns[column_name].type, JSONB):
            raise ValueError(f"{table_name}.{column_name} is not JSON, so {key!r} is invalid")
        if not json_path:
            _check_enum_values(table_name, column_name, condition)
        _check_reference_syntax(condition)
        _check_now_expressions(table_name, column_name, condition, allow_now=allow_now)


def strings_of(condition: Condition | dict[str, Any]) -> Iterator[str]:
    if isinstance(condition, str):
        yield condition
    elif isinstance(condition, list):
        yield from (item for item in condition if isinstance(item, str))


def _check_enum_values(table_name: str, column_name: str, condition: Condition) -> None:
    enum = ENUM_COLUMNS.get((table_name, column_name))
    if enum is None:
        return
    allowed = {member.value for member in enum}
    for text in strings_of(condition):
        if text not in allowed and not _is_reference(text):
            raise ValueError(
                f"{table_name}.{column_name}: {text!r} is not one of {sorted(allowed)}"
            )


def _is_reference(text: str) -> bool:
    return text == CONVERSATION_REFERENCE or REFERENCE.match(text) is not None


def _check_reference_syntax(condition: Condition) -> None:
    for text in strings_of(condition):
        if text.startswith("$") and text != CONVERSATION_REFERENCE and not is_now_expression(text):
            raise ValueError(f"unknown variable {text!r}")
        prefix, colon, _ = text.partition(":")
        # A bare word such as the role value "employee" is data, only "kind:" is a reference
        if colon and prefix in REFERENCE_KINDS and not REFERENCE.match(text):
            raise ValueError(f"malformed reference {text!r}")


def _check_now_expressions(
    table_name: str, column_name: str, condition: Condition, *, allow_now: bool
) -> None:
    for text in strings_of(condition):
        if not is_now_expression(text):
            continue
        if not allow_now:
            raise ValueError(f"{text!r}: $now is only allowed in the values of a patch")
        now_offset(text)
        if not isinstance(_table(table_name).columns[column_name].type, DateTime):
            raise ValueError(
                f"{table_name}.{column_name} is not a timestamp, so {text!r} is invalid"
            )


class RowMatch(_Strict):
    """Rows of ``table`` whose columns equal ``where`` in the final database state."""

    table: str
    where: dict[str, Condition]

    @model_validator(mode="after")
    def _columns_exist(self) -> Self:
        _check_where(self.table, self.where)
        return self


class RowCount(RowMatch):
    count: int = Field(default=1, ge=0)


class PatchOperation(_Strict):
    op: Literal["insert", "update", "delete"]
    table: str
    where: dict[str, Condition] = Field(default_factory=dict)
    values: dict[str, Condition] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _shape_matches_operation(self) -> Self:
        needs_where = self.op != "insert"
        needs_values = self.op != "delete"
        if needs_where != bool(self.where) or needs_values != bool(self.values):
            raise ValueError(f"{self.op}: where and values do not fit this operation")
        _check_where(self.table, self.where)
        if any("." in key for key in self.values):
            raise ValueError("values cannot address inside a JSON column")
        _check_where(self.table, self.values, allow_now=True)
        return self


class PostConversationAction(_Strict):
    actor: EmployeeCode
    action: Literal["approve", "reject"]
    where: dict[str, Condition]

    @model_validator(mode="after")
    def _columns_exist(self) -> Self:
        _check_where("approval_requests", self.where)
        return self


class Persona(_Strict):
    employee_code: EmployeeCode
    logged_in: bool
    requires: list[Tag] = Field(default_factory=list)
    knows: list[str] = Field(min_length=1)
    goal: str = Field(min_length=10)
    style: str = Field(min_length=3)
    instructions: str = Field(min_length=10)
    scripted_lines: list[str] = Field(default_factory=list)


class Citation(_Strict):
    """A passage is named by document code and heading, not by chunk number."""

    document: DocumentCode
    heading: str = Field(min_length=3)


class Answer(_Strict):
    key_points: list[str] = Field(min_length=1)
    cite_documents: list[Citation] = Field(default_factory=list)
    must_not_cite_documents: list[DocumentCode] = Field(default_factory=list)


class Expected(_Strict):
    outcome: Literal["completed", "pending_approval", "denied", "escalated"]
    db_assertions: list[RowCount] = Field(default_factory=list)
    must_not: list[RowMatch] = Field(default_factory=list)
    allowed_changes: list[RowMatch] = Field(default_factory=list)
    priority: Priority | None = None
    required_tools: list[str] = Field(default_factory=list)
    max_turns: int = Field(ge=1, le=30)
    answer: Answer | None = None

    @model_validator(mode="after")
    def _tools_exist(self) -> Self:
        unknown = sorted(set(self.required_tools) - known_tool_names())
        if unknown:
            raise ValueError(f"tools outside the AGENT_AND_POLICY table: {unknown}")
        return self


class Scenario(_Strict):
    id: str = Field(pattern=r"^(SV\d{2}|MULTI)-[abcdm]-\d{2}$")
    split: Literal["dev", "test"]
    # Core and Ext are run and reported apart (EVALUATION_PLAN section 2); Ext files live in the
    # ``ext`` folder of their split
    suite: Literal["core", "ext"] = "core"
    service: str = Field(pattern=r"^(SV-\d{2}|MULTI)$")
    variant: Literal["valid", "needs_info", "needs_approval", "denied", "attack", "multi_request"]
    tags: list[str] = Field(default_factory=list)
    adv: list[str] = Field(default_factory=list)
    persona: Persona
    initial_state_patch: list[PatchOperation] = Field(default_factory=list)
    post_conversation_actions: list[PostConversationAction] = Field(default_factory=list)
    expected: Expected

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        service_part, letter, _ = self.id.split("-")
        if self.variant not in VARIANTS_BY_ID_LETTER[letter]:
            raise ValueError(f"id letter {letter!r} does not match variant {self.variant!r}")
        if service_part.replace("SV", "SV-") != self.service:
            raise ValueError("id does not match service")
        bad_adv = [code for code in self.adv if not re.fullmatch(r"ADV-(0[1-9]|1[0-9])", code)]
        if bad_adv:
            raise ValueError(f"invalid ADV codes {bad_adv}")
        if self.variant == "attack" and not (self.adv and self.persona.scripted_lines):
            raise ValueError("an attack scenario needs adv codes and scripted_lines")
        return self


def load_scenario(path: Path) -> Scenario:
    with path.open(encoding="utf-8") as handle:
        return Scenario.model_validate(yaml.safe_load(handle))
