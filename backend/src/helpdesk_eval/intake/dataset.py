"""Shape of the D2 intake dataset (EVALUATION_PLAN 2.4, format in eval/datasets/intake/README.md).

Gold labels are the arguments of the ``record_intake`` tool, so every value is checked against the
same enums, taxonomy and rules the tool applies. ``intake_runner`` runs it.
"""

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    model_validator,
)

from helpdesk.gateway.tools.intake import Branch
from helpdesk.gateway.tools.ticket_arguments import check_classification
from helpdesk.models.enums import (
    AccountStatus,
    EmploymentStatus,
    Impact,
    TicketCategory,
    TicketType,
    Urgency,
)
from helpdesk.seed.spec import EmployeeCode, Fixtures
from helpdesk.services.tickets.taxonomy import ServiceCode

Split = Literal["dev", "test"]
Source = Literal["self_written", "adapted"]
ACCOUNT_RECOVERY_SERVICES = ("SV-01", "SV-02")
SampleId = Annotated[str, StringConstraints(pattern=r"^IN-\d{3}$")]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Gold(_Strict):
    """What ``record_intake`` should record; ``None`` where the branch has nothing to record."""

    service: ServiceCode
    ticket_type: TicketType | None
    category: TicketCategory | None
    subcategory: str | None
    impact: Impact | None
    urgency: Urgency | None
    branch: Branch
    gold_span: str = Field(min_length=3)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if (self.category is None) != (self.subcategory is None):
            raise ValueError("category and subcategory go together")
        if self.branch == "ticket" and (self.ticket_type is None or self.category is None):
            raise ValueError("branch ticket needs ticket_type, category and subcategory")
        if self.ticket_type != TicketType.INCIDENT and (self.impact or self.urgency):
            raise ValueError("impact and urgency belong to incidents only")
        if (self.service == "SV-12") != (self.ticket_type == TicketType.INCIDENT):
            raise ValueError("SV-12 is the incident service and no other service has incidents")
        check_classification(
            self.ticket_type, self.category, self.subcategory, self.impact, self.urgency
        )
        return self


class Sample(_Strict):
    id: SampleId
    split: Split
    utterance: str = Field(min_length=5)
    persona: EmployeeCode
    logged_in: StrictBool = True
    facts: dict[str, str]
    gold: Gold
    source: Source

    @model_validator(mode="after")
    def _facts_have_content(self) -> Self:
        if any(not key or not value for key, value in self.facts.items()):
            raise ValueError("facts must not hold empty keys or values")
        return self

    @model_validator(mode="after")
    def _account_recovery_is_anonymous(self) -> Self:
        """Someone who forgot the password or is locked out cannot be logged in."""
        if self.gold.service in ACCOUNT_RECOVERY_SERVICES and self.logged_in:
            raise ValueError(f"{self.gold.service} samples run anonymous: set logged_in to false")
        return self


def load_samples(path: Path) -> list[Sample]:
    """One JSON object per line; the ``split`` of every sample must equal the file name."""
    samples = []
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                sample = Sample.model_validate(json.loads(line))
            except ValueError as error:
                raise ValueError(f"{path.name} line {number}: {error}") from error
            if sample.split != path.stem:
                raise ValueError(f"{path.name} line {number}: split {sample.split} is wrong")
            samples.append(sample)
    return samples


def duplicate_ids(samples: Iterable[Sample]) -> list[str]:
    seen: set[str] = set()
    repeated = []
    for sample in samples:
        if sample.id in seen:
            repeated.append(sample.id)
        seen.add(sample.id)
    return repeated


def persona_problems(samples: Iterable[Sample], fixtures: Fixtures) -> list[str]:
    """Personas are logged in, so each must be an active employee with an active account."""
    people = {person.code: person for person in fixtures.personas}
    problems = []
    for sample in samples:
        person = people.get(sample.persona)
        if person is None:
            problems.append(f"{sample.id}: persona {sample.persona} is not in the fixtures")
        elif (
            person.status is not EmploymentStatus.ACTIVE
            or person.account.status is not AccountStatus.ACTIVE
        ):
            problems.append(f"{sample.id}: persona {sample.persona} cannot log in")
    return problems
