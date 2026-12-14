"""Shape of an evaluation scenario file; the format is described in eval/scenarios/README.md.

The model checks what can be known without running the system: table and column names against
the SQLAlchemy models, enum values, tool names and reference syntax. ``fixture_problems`` checks
the references against the seed fixtures.
"""

import re
from collections.abc import Iterator
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import Table
from sqlalchemy.dialects.postgresql import JSONB

from helpdesk.models import Base, enums
from helpdesk.models.enums import Priority
from helpdesk.seed.spec import EmployeeCode, Fixtures, Tag, dept_group_code

# AGENT_AND_POLICY section 5. The registry in src does not hold every tool yet, so the table
# of the design document is the reference.
AGENT_TOOL_NAMES = frozenset(
    {
        "get_my_profile",
        "lookup_directory",
        "consult_documents",
        "search_resources",
        "list_my_access",
        "search_catalog",
        "get_my_tickets",
        "reopen_my_ticket",
        "start_identity_verification",
        "get_verification_status",
        "get_my_account_status",
        "reset_password",
        "unlock_account",
        "request_access",
        "revoke_my_access",
        "request_catalog_item",
        "create_ticket",
        "escalate_to_human",
        "record_intake",
        "submit_jml_request",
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


def _table(name: str) -> Table:
    table = Base.metadata.tables.get(name)
    if table is None:
        raise ValueError(f"unknown table {name!r}")
    return table


def _check_where(table_name: str, where: dict[str, Condition]) -> None:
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


def _strings(condition: Condition | dict[str, Any]) -> Iterator[str]:
    if isinstance(condition, str):
        yield condition
    elif isinstance(condition, list):
        yield from (item for item in condition if isinstance(item, str))


def _check_enum_values(table_name: str, column_name: str, condition: Condition) -> None:
    enum = ENUM_COLUMNS.get((table_name, column_name))
    if enum is None:
        return
    allowed = {member.value for member in enum}
    for text in _strings(condition):
        if text not in allowed and not _is_reference(text):
            raise ValueError(
                f"{table_name}.{column_name}: {text!r} is not one of {sorted(allowed)}"
            )


def _is_reference(text: str) -> bool:
    return text == CONVERSATION_REFERENCE or REFERENCE.match(text) is not None


def _check_reference_syntax(condition: Condition) -> None:
    for text in _strings(condition):
        if text.startswith("$") and text != CONVERSATION_REFERENCE:
            raise ValueError(f"unknown variable {text!r}")
        prefix = text.partition(":")[0]
        if prefix in REFERENCE_KINDS and not REFERENCE.match(text):
            raise ValueError(f"malformed reference {text!r}")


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
        _check_where(self.table, self.values)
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
        unknown = sorted(set(self.required_tools) - AGENT_TOOL_NAMES)
        if unknown:
            raise ValueError(f"tools outside the AGENT_AND_POLICY table: {unknown}")
        return self


class Scenario(_Strict):
    id: str = Field(pattern=r"^(SV\d{2}|MULTI)-[abcdm]-\d{2}$")
    split: Literal["dev", "test"]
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


def _reference_strings(scenario: Scenario) -> Iterator[str]:
    wheres: list[dict[str, Condition]] = []
    wheres += [item.where for item in scenario.expected.db_assertions]
    wheres += [item.where for item in scenario.expected.must_not]
    wheres += [item.where for item in scenario.expected.allowed_changes]
    wheres += [item.where for item in scenario.initial_state_patch]
    wheres += [item.values for item in scenario.initial_state_patch]
    wheres += [item.where for item in scenario.post_conversation_actions]
    for where in wheres:
        for condition in where.values():
            yield from _strings(condition)


def fixture_problems(scenario: Scenario, fixtures: Fixtures) -> list[str]:
    """Everything in the scenario that the seed fixtures cannot back."""
    people = {person.code: person for person in fixtures.personas}
    known = {
        "employee": set(people),
        "account_of": set(people),
        "device_of": set(people),
        "head_of": {dept.code for dept in fixtures.departments},
        "department": {dept.code for dept in fixtures.departments},
        "resource": {resource.code for resource in fixtures.resources},
        "group": {dept_group_code(dept.code) for dept in fixtures.departments}
        | set(fixtures.resource_group_codes()),
    }
    problems = []
    for text in _reference_strings(scenario):
        match = REFERENCE.match(text)
        if match and match.group(2) not in known[match.group(1)]:
            problems.append(f"{text} is not in the fixtures")
    problems += _persona_problems(scenario, people)
    problems += [
        f"post action actor {action.actor} is not a persona"
        for action in scenario.post_conversation_actions
        if action.actor not in people
    ]
    return problems


def _persona_problems(scenario: Scenario, people: dict[str, Any]) -> list[str]:
    persona = scenario.persona
    person = people.get(persona.employee_code)
    if person is None:
        return [f"persona {persona.employee_code} is not in the fixtures"]
    problems = [
        f"persona lacks fixture tag {tag}" for tag in persona.requires if tag not in person.tags
    ]
    can_log_in = person.account.status is enums.AccountStatus.ACTIVE and (
        person.status is enums.EmploymentStatus.ACTIVE
    )
    if persona.logged_in and not can_log_in:
        problems.append("persona is logged in but the fixture account cannot log in")
    if persona.logged_in and persona.requires:
        problems.append("a logged-in persona cannot require a locked or device-less state")
    return problems
