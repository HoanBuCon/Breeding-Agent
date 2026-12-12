import json

import pytest

from helpdesk.agent.llm.pricing import PriceTable
from helpdesk.agent.llm.provider import Usage

TABLE = {"m": {"input_hit": 0.1, "input_miss": 1.0, "output": 2.0, "effective_date": "2026-12-01"}}


def test_cost_uses_cache_split() -> None:
    usage = Usage(
        prompt_tokens=1_500_000,
        completion_tokens=500_000,
        cache_hit_tokens=1_000_000,
        cache_miss_tokens=500_000,
    )
    assert PriceTable.from_dict(TABLE).cost_usd("m", usage) == pytest.approx(0.1 + 0.5 + 1.0)


def test_without_cache_split_prompt_is_billed_as_miss() -> None:
    usage = Usage(prompt_tokens=1_000_000, completion_tokens=0)
    assert PriceTable.from_dict(TABLE).cost_usd("m", usage) == pytest.approx(1.0)


def test_unknown_model_has_no_cost_not_zero() -> None:
    assert PriceTable.from_dict(TABLE).cost_usd("other", Usage(prompt_tokens=5)) is None
    assert PriceTable().cost_usd("m", Usage()) is None


def test_from_json_and_effective_date() -> None:
    table = PriceTable.from_json(json.dumps(TABLE))
    price = table.price_for("m")
    assert price is not None
    assert price.effective_date.isoformat() == "2026-12-01"


@pytest.mark.parametrize(
    "entry",
    [
        {"input_hit": 1, "input_miss": 1, "output": 1},  # no date
        {"input_hit": 1, "input_miss": 1, "output": 1, "effective_date": "yesterday"},
        {"input_hit": -1, "input_miss": 1, "output": 1, "effective_date": "2026-12-01"},
        {"input_hit": "1", "input_miss": 1, "output": 1, "effective_date": "2026-12-01"},
        {"input_miss": 1, "output": 1, "effective_date": "2026-12-01"},
    ],
)
def test_invalid_entries_are_rejected(entry: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        PriceTable.from_dict({"m": entry})
