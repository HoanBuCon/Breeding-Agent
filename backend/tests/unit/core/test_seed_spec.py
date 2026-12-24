import random
from typing import Any

import pytest
from pydantic import ValidationError

from helpdesk.seed.people import generate_people
from helpdesk.seed.spec import Fixtures, load_fixtures

# Every intended state of SRS section 5 (plus the BR-08 chain cases) must be shown by a persona.
REQUIRED_TAGS = {
    "locked_failed_logins",
    "security_hold",
    "pre_hire",
    "terminated_account_active",
    "mover_old_access",
    "excess_access",
    "privileged_account",
    "no_device",
    "requester_is_owner",
    "director",
    "inactive_resource_owner",
    "inactive_manager",
}


def test_fixtures_load_and_cover_every_required_state() -> None:
    fixtures = load_fixtures()
    tags = {tag for p in fixtures.personas for tag in p.tags}
    assert tags >= REQUIRED_TAGS
    assert len(fixtures.departments) == 6
    assert len(fixtures.resources) == 10
    assert all(p.purpose.strip() for p in fixtures.personas)


def test_generation_is_reproducible_and_independent_of_global_random() -> None:
    fixtures = load_fixtures()
    random.seed(1)
    first = generate_people(fixtures, seed=42)
    random.seed(2)
    random.random()  # noqa: S311
    second = generate_people(fixtures, seed=42)
    assert first == second
    assert first != generate_people(fixtures, seed=43)


def _fixture_data() -> dict[str, Any]:
    return load_fixtures().model_dump(mode="json")


def test_cross_reference_errors_are_caught_at_load_time() -> None:
    data = _fixture_data()
    data["personas"][5]["groups"] = ["GRP-RES-NOPE"]
    with pytest.raises(ValidationError, match="unknown groups"):
        Fixtures.model_validate(data)

    data = _fixture_data()
    data["resources"][0]["owner"] = "NV9999"
    with pytest.raises(ValidationError, match="unknown owner"):
        Fixtures.model_validate(data)

    data = _fixture_data()
    data["departments"][0]["head"] = "NV0004"  # head of BGD must be a BGD persona
    with pytest.raises(ValidationError, match="must be a persona of that department"):
        Fixtures.model_validate(data)
