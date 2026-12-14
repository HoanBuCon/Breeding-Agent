"""Token cost from a price table that is supplied by configuration (ADR-004).

No prices are shipped: they change, and inventing them would put wrong numbers in the report.
An unknown model has no cost (``None``), which is deliberately different from a cost of 0.
"""

import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from helpdesk.agent.llm.provider import Usage

_PER = 1_000_000


@dataclass(frozen=True, slots=True)
class ModelPrice:
    input_hit_per_m: float  # USD per 1M prompt tokens served from the context cache
    input_miss_per_m: float  # USD per 1M prompt tokens not in the cache
    output_per_m: float  # USD per 1M completion tokens
    effective_date: date


def _number(model: str, entry: Mapping[str, Any], key: str) -> float:
    value = entry.get(key)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"price for {model!r}: {key!r} must be a number")
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"price for {model!r}: {key!r} must be finite and >= 0")
    return float(value)


class PriceTable:
    """``{model: {input_hit, input_miss, output (USD per 1M), effective_date (YYYY-MM-DD)}}``.

    The file has no comments (JSON). ``config/llm_prices.json`` holds the PEAK-hour prices of
    ADR-004 because one model has a single price here and the daily budget must be an upper
    bound; off-peak runs cost half as much.
    """

    def __init__(self, prices: Mapping[str, ModelPrice] | None = None) -> None:
        self._prices = dict(prices or {})

    @classmethod
    def from_dict(cls, data: Mapping[str, Mapping[str, Any]]) -> "PriceTable":
        prices: dict[str, ModelPrice] = {}
        for model, entry in data.items():
            try:
                effective = date.fromisoformat(str(entry["effective_date"]))
            except (KeyError, ValueError) as exc:
                raise ValueError(f"price for {model!r}: effective_date must be YYYY-MM-DD") from exc
            prices[model] = ModelPrice(
                _number(model, entry, "input_hit"),
                _number(model, entry, "input_miss"),
                _number(model, entry, "output"),
                effective,
            )
        return cls(prices)

    @classmethod
    def from_json(cls, text: str) -> "PriceTable":
        data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError("price table JSON must be an object")
        return cls.from_dict(data)

    @classmethod
    def from_file(cls, path: Path) -> "PriceTable":
        return cls.from_json(path.read_text(encoding="utf-8"))

    def price_for(self, model: str) -> ModelPrice | None:
        return self._prices.get(model)

    def cost_usd(self, model: str, usage: Usage) -> float | None:
        price = self._prices.get(model)
        if price is None:
            return None
        hit, miss = usage.cache_hit_tokens, usage.cache_miss_tokens
        if hit + miss == 0:
            # The provider gave no cache split: bill the whole prompt as a miss (upper bound).
            miss = usage.prompt_tokens
        return (
            hit * price.input_hit_per_m
            + miss * price.input_miss_per_m
            + usage.completion_tokens * price.output_per_m
        ) / _PER
