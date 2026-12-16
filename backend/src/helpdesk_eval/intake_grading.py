"""Grades one intake sample: the arguments of the first record_intake call against the gold.

Only fields are compared. A field is graded when the gold has a value for it, so the impact of a
service request is not part of any denominator. The priority is not graded again because it
follows from impact and urgency through the matrix (EVALUATION_PLAN 2.4).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from helpdesk_eval.intake_dataset import Gold

FIELDS = ("branch", "ticket_type", "service", "category", "subcategory", "impact", "urgency")
# The tool names the service ``service_code``; the dataset names it ``service``
_TOOL_ARGUMENT = {"service": "service_code"}

FieldValues = dict[str, str | None]


@dataclass(frozen=True, slots=True)
class IntakeGrade:
    """``field_correct`` is None for a field the gold does not apply to."""

    recorded: bool
    field_correct: dict[str, bool | None]

    @property
    def all_correct(self) -> bool:
        return all(correct is not False for correct in self.field_correct.values())


def gold_fields(gold: Gold) -> FieldValues:
    dumped = gold.model_dump(mode="json")
    return {name: dumped[name] for name in FIELDS}


def recorded_fields(arguments: Mapping[str, Any]) -> FieldValues:
    return {name: arguments.get(_TOOL_ARGUMENT.get(name, name)) for name in FIELDS}


def grade_intake(gold: FieldValues, recorded: FieldValues | None) -> IntakeGrade:
    """``recorded`` is None when the agent never called record_intake: every graded field is
    then wrong."""
    return IntakeGrade(
        recorded=recorded is not None,
        field_correct={
            name: None
            if gold[name] is None
            else recorded is not None and recorded[name] == gold[name]
            for name in FIELDS
        },
    )
