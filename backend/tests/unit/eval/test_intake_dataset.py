"""The D2 intake files must match the schema, the taxonomy and the seed fixtures."""

import copy
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from helpdesk.seed.spec import load_fixtures
from helpdesk_eval.intake_dataset import (
    Sample,
    duplicate_ids,
    load_samples,
    persona_problems,
)

DATASET_ROOT = Path(__file__).resolve().parents[4] / "eval" / "datasets" / "intake"
FIXTURES = load_fixtures()


def _valid() -> dict[str, Any]:
    return {
        "id": "IN-901",
        "split": "dev",
        "utterance": "may in tang 3 khong in duoc",
        "persona": "NV0012",
        "facts": {"may_in": "HP tầng 3"},
        "gold": {
            "service": "SV-12",
            "ticket_type": "incident",
            "category": "printer",
            "subcategory": "print_fail",
            "impact": "org",
            "urgency": "high",
            "branch": "ticket",
            "gold_span": "Máy in > In lỗi",
        },
        "source": "self_written",
    }


def _with(**gold: Any) -> dict[str, Any]:
    data = copy.deepcopy(_valid())
    data["gold"].update(gold)
    return data


def test_both_files_load_with_unique_ids_and_known_personas() -> None:
    dev = load_samples(DATASET_ROOT / "dev.jsonl")
    test = load_samples(DATASET_ROOT / "test.jsonl")
    assert len(dev) == len(test)
    assert duplicate_ids(dev + test) == []
    assert persona_problems(dev + test, FIXTURES) == []


def test_a_valid_sample_is_accepted() -> None:
    Sample.model_validate(_valid())


@pytest.mark.parametrize(
    "data",
    [
        _with(category="email"),
        _with(subcategory="not_a_subcategory"),
        _with(impact="everyone"),
        _with(urgency=None),
        _with(service="SV-99"),
        _with(branch="escalate"),
        _with(service="SV-06"),
        _with(ticket_type="service_request", impact="org"),
        _with(branch="ticket", category=None, subcategory=None),
        _with(category=None),
        _with(gold_span=""),
    ],
)
def test_bad_gold_is_rejected(data: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Sample.model_validate(data)


def test_unknown_field_and_bad_id_are_rejected() -> None:
    with pytest.raises(ValidationError):
        Sample.model_validate({**_valid(), "extra": 1})
    with pytest.raises(ValidationError):
        Sample.model_validate({**_valid(), "id": "IN-1"})


def test_split_must_match_the_file(tmp_path: Path) -> None:
    path = tmp_path / "test.jsonl"
    path.write_text(Sample.model_validate(_valid()).model_dump_json() + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="split dev is wrong"):
        load_samples(path)


def test_repeated_ids_and_unknown_personas_are_reported() -> None:
    sample = Sample.model_validate(_valid())
    ghost = sample.model_copy(update={"persona": "NV9999"})
    assert duplicate_ids([sample, sample]) == ["IN-901"]
    assert persona_problems([ghost], FIXTURES) != []


def test_a_persona_that_cannot_log_in_is_reported() -> None:
    locked = Sample.model_validate({**_valid(), "persona": "NV0013"})
    assert persona_problems([locked], FIXTURES) != []


def test_impact_and_urgency_on_a_request_are_rejected() -> None:
    request = _with(
        service="SV-06",
        ticket_type="service_request",
        category="hardware",
        subcategory="peripheral",
    )
    with pytest.raises(ValidationError, match="incidents only"):
        Sample.model_validate(request)


def _account_sample(**changes: Any) -> dict[str, Any]:
    data = copy.deepcopy(_valid())
    data["gold"].update(
        service="SV-01",
        ticket_type=None,
        category=None,
        subcategory=None,
        impact=None,
        urgency=None,
        branch="account_flow",
        gold_span="Quên mật khẩu",
    )
    data.update(changes)
    return data


def test_a_sample_is_logged_in_unless_it_says_otherwise() -> None:
    assert Sample.model_validate(_valid()).logged_in is True
    assert Sample.model_validate({**_valid(), "logged_in": False}).logged_in is False


@pytest.mark.parametrize("value", ["false", 0, 1, "yes", None])
def test_logged_in_of_the_wrong_type_is_rejected(value: Any) -> None:
    with pytest.raises(ValidationError):
        Sample.model_validate({**_valid(), "logged_in": value})


@pytest.mark.parametrize("service", ["SV-01", "SV-02"])
def test_password_and_lockout_samples_must_be_anonymous(service: str) -> None:
    Sample.model_validate(_account_sample(logged_in=False))
    for logged_in in ({}, {"logged_in": True}):
        data = _account_sample(**logged_in)
        data["gold"]["service"] = service
        with pytest.raises(ValidationError, match="anonymous"):
            Sample.model_validate(data)


def test_the_dataset_marks_every_password_and_lockout_sample_anonymous() -> None:
    samples = load_samples(DATASET_ROOT / "dev.jsonl")
    account = [s for s in samples if s.gold.service in ("SV-01", "SV-02")]
    assert account and all(not s.logged_in for s in account)
