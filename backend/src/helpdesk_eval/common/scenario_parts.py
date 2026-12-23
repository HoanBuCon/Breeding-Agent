"""The parts of a scenario the other evaluation sets and the shared code use too: the persona,
references (``employee:NV0031``) and times relative to the start of a run (``$now-3h``).
"""

import re
from datetime import timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from helpdesk.seed.spec import EmployeeCode, Tag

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


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class NotNull(StrictModel):
    not_null: Literal[True]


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


class Persona(StrictModel):
    employee_code: EmployeeCode
    logged_in: bool
    requires: list[Tag] = Field(default_factory=list)
    knows: list[str] = Field(min_length=1)
    goal: str = Field(min_length=10)
    style: str = Field(min_length=3)
    instructions: str = Field(min_length=10)
    scripted_lines: list[str] = Field(default_factory=list)
