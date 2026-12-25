"""The D2 intake files must match the schema, the taxonomy and the seed fixtures."""

import copy
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from helpdesk.seed.spec import load_fixtures
from helpdesk_eval.intake.dataset import Sample, duplicate_ids, load_samples, persona_problems

EVAL_ROOT = Path(__file__).resolve().parents[4] / "eval"
DATASET_ROOT = EVAL_ROOT / "datasets" / "intake"
HOLDOUT = EVAL_ROOT / "holdout2" / "intake" / "test.jsonl"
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


def test_all_files_load_with_unique_ids_and_known_personas() -> None:
    dev = load_samples(DATASET_ROOT / "dev.jsonl")
    test = load_samples(DATASET_ROOT / "test.jsonl")
    holdout = load_samples(HOLDOUT)
    assert len(dev) == len(test) == len(holdout)
    assert duplicate_ids(dev + test + holdout) == []
    assert persona_problems(dev + test + holdout, FIXTURES) == []


def test_a_persona_that_cannot_log_in_is_reported() -> None:
    locked = Sample.model_validate({**_valid(), "persona": "NV0013"})
    assert persona_problems([locked], FIXTURES) != []


def test_bad_gold_is_rejected() -> None:
    Sample.model_validate(_valid())
    for data in (
        _with(subcategory="not_a_subcategory"),
        _with(urgency=None),
        _with(service="SV-99"),
        _with(ticket_type="service_request", impact="org"),
    ):
        with pytest.raises(ValidationError):
            Sample.model_validate(data)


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


@pytest.mark.parametrize("service", ["SV-01", "SV-02"])
def test_password_and_lockout_samples_must_be_anonymous(service: str) -> None:
    Sample.model_validate(_account_sample(logged_in=False))
    for logged_in in ({}, {"logged_in": True}):
        data = _account_sample(**logged_in)
        data["gold"]["service"] = service
        with pytest.raises(ValidationError, match="anonymous"):
            Sample.model_validate(data)
