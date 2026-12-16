from pathlib import Path

import pytest

from helpdesk.agent.llm.pricing import PriceTable
from helpdesk.agent.llm.provider import Usage

PRICE_FILE = Path(__file__).resolve().parents[4] / "config" / "llm_prices.json"


@pytest.fixture(scope="module")
def table() -> PriceTable:
    return PriceTable.from_file(PRICE_FILE)


def test_the_shipped_file_holds_the_peak_prices_of_adr_004(table: PriceTable) -> None:
    price = table.price_for("deepseek-flash")

    assert price is not None
    assert (price.input_hit_per_m, price.input_miss_per_m, price.output_per_m) == (0.006, 0.3, 1.2)
    assert price.effective_date.isoformat() == "2026-12-13"


def test_a_full_turn_of_input_costs_what_adr_004_states(table: PriceTable) -> None:
    usage = Usage(prompt_tokens=60_000, cache_miss_tokens=60_000)

    assert table.cost_usd("deepseek-flash", usage) == pytest.approx(0.018)
