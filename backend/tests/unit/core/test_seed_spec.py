import random
from typing import Any

import pytest
from pydantic import ValidationError

from helpdesk.models.enums import AccountStatus, EmploymentStatus, LockReason
from helpdesk.seed.demo import demo_accounts
from helpdesk.seed.people import assign_usernames, generate_people
from helpdesk.seed.spec import AccountSpec, Fixtures, PersonSpec, load_fixtures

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


def test_persona_codes_are_unique_and_generated_ones_come_after() -> None:
    fixtures = load_fixtures()
    generated = generate_people(fixtures, seed=1)
    persona_codes = {p.code for p in fixtures.personas}
    assert persona_codes.isdisjoint(p.code for p in generated)
    assert min(p.number for p in generated) == fixtures.last_persona_number + 1
    assert len(fixtures.personas) + len(generated) == 55


def test_generation_is_reproducible_and_independent_of_global_random() -> None:
    fixtures = load_fixtures()
    random.seed(1)
    first = generate_people(fixtures, seed=42)
    random.seed(2)
    random.random()  # noqa: S311
    second = generate_people(fixtures, seed=42)
    assert first == second
    assert first != generate_people(fixtures, seed=43)


def test_usernames_are_unique_and_personas_do_not_depend_on_generated() -> None:
    fixtures = load_fixtures()
    everyone = [*fixtures.personas, *generate_people(fixtures, seed=1)]
    names = assign_usernames(everyone)
    assert len(set(names.values())) == len(everyone)
    assert names == {**names, **assign_usernames(fixtures.personas)}
    assert names["NV0001"] == "baotq"


def test_demo_accounts_hide_nothing_secret_and_skip_missing_devices() -> None:
    accounts = {a.code: a for a in demo_accounts("k" * 32)}
    assert accounts["NV0016"].phone_token is None
    assert accounts["NV0031"].phone_token
    assert accounts["NV0004"].role == "it_admin"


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


def test_unknown_keys_and_tags_are_rejected() -> None:
    data = _fixture_data()
    data["personas"][0]["typo_field"] = 1
    with pytest.raises(ValidationError):
        Fixtures.model_validate(data)
    data = _fixture_data()
    data["personas"][0]["tags"] = ["not_a_state"]
    with pytest.raises(ValidationError):
        Fixtures.model_validate(data)


def test_account_state_consistency() -> None:
    with pytest.raises(ValidationError, match="lock_reason"):
        AccountSpec(status=AccountStatus.LOCKED)
    with pytest.raises(ValidationError, match="expires"):
        AccountSpec(status=AccountStatus.LOCKED, lock_reason=LockReason.FAILED_LOGINS)
    with pytest.raises(ValidationError, match="never does"):
        AccountSpec(
            status=AccountStatus.LOCKED, lock_reason=LockReason.SECURITY_HOLD, locked_for_minutes=5
        )
    with pytest.raises(ValidationError, match="no password"):
        AccountSpec(status=AccountStatus.NOT_PROVISIONED)
    with pytest.raises(ValidationError, match="disabled_days_ago"):
        AccountSpec(status=AccountStatus.DISABLED)


def test_person_dates_must_match_status() -> None:
    base: dict[str, Any] = {
        "code": "NV0099",
        "name": "Người Thử Nghiệm",
        "department": "KT",
        "title": "x",
        "role": "employee",
        "purpose": "dùng cho kiểm thử",
    }
    with pytest.raises(ValidationError):
        PersonSpec(**base, status=EmploymentStatus.PRE_HIRE, hired_days_ago=3)
    with pytest.raises(ValidationError):
        PersonSpec(**base, status=EmploymentStatus.TERMINATED, hired_days_ago=3)
    with pytest.raises(ValidationError):
        PersonSpec(**base)
    assert PersonSpec(**base, hired_days_ago=3).number == 99
