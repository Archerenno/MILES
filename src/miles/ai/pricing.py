"""Claude API prices and the cost of a call, in exact decimal arithmetic.

Prices are US dollars per million tokens, which is the same number as US
micro-dollars per token. Costs are returned in micros (millionths of a dollar)
of US and New Zealand dollars, each rounded up, so spend is never undercounted.
"""

import decimal
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from types import MappingProxyType

PRICES_AS_OF = date(2026, 12, 17)
"""The day the prices below were checked against the Claude API price page."""

LONG_PROMPT_THRESHOLD_TOKENS = 100_000
"""A prompt over this many tokens pays a model's long-prompt prices, if it has them."""

# Enough digits that nothing is rounded before the final rounding up.
_CONTEXT = decimal.Context(prec=80, rounding=decimal.ROUND_CEILING)


@dataclass(frozen=True)
class Rates:
    input_usd_per_mtok: Decimal
    output_usd_per_mtok: Decimal


@dataclass(frozen=True)
class ModelPrice:
    base: Rates
    long_prompt: Rates | None
    cache_read_multiplier: Decimal
    cache_write_5m_multiplier: Decimal
    cache_write_1h_multiplier: Decimal


@dataclass(frozen=True)
class Cost:
    usd_micros: int
    nzd_micros: int


class UnknownModel(Exception):
    """The model ID isn't in the price table. It is never priced as free."""

    def __init__(self, model: str) -> None:
        super().__init__(f"no price for model {model!r}")
        self.model = model


PRICES: Mapping[str, ModelPrice] = MappingProxyType(
    {
        "claude-haiku-5-5": ModelPrice(
            base=Rates(Decimal("0.10"), Decimal("0.50")),
            long_prompt=Rates(Decimal("0.50"), Decimal("2.50")),
            cache_read_multiplier=Decimal("0.1"),
            cache_write_5m_multiplier=Decimal("1.25"),
            cache_write_1h_multiplier=Decimal("2"),
        ),
        "claude-sonnet-5-5": ModelPrice(
            base=Rates(Decimal("2.00"), Decimal("10.00")),
            long_prompt=None,
            cache_read_multiplier=Decimal("0.05"),
            cache_write_5m_multiplier=Decimal("1.25"),
            cache_write_1h_multiplier=Decimal("2"),
        ),
    }
)


def _price(model: str) -> ModelPrice:
    try:
        return PRICES[model]
    except KeyError, TypeError:
        raise UnknownModel(model) from None


def _check_count(name: str, value: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an int, not {type(value).__name__}")
    if value < 0:
        raise ValueError(f"{name} must not be negative, got {value}")


def _check_rate(nzd_per_usd: Decimal) -> None:
    if not isinstance(nzd_per_usd, Decimal):
        raise TypeError(
            f"nzd_per_usd must be a Decimal, not {type(nzd_per_usd).__name__}"
        )
    if not nzd_per_usd.is_finite() or nzd_per_usd <= 0:
        raise ValueError(f"nzd_per_usd must be greater than zero, got {nzd_per_usd}")


def _round_up(value: Decimal) -> int:
    return int(
        value.to_integral_value(rounding=decimal.ROUND_CEILING, context=_CONTEXT)
    )


def cost(
    model: str,
    *,
    input_tokens: int,
    cache_write_5m_tokens: int,
    cache_write_1h_tokens: int,
    cache_read_tokens: int,
    output_tokens: int,
    nzd_per_usd: Decimal,
) -> Cost:
    """The cost of one request. ``input_tokens`` is uncached input only."""
    price = _price(model)
    counts = {
        "input_tokens": input_tokens,
        "cache_write_5m_tokens": cache_write_5m_tokens,
        "cache_write_1h_tokens": cache_write_1h_tokens,
        "cache_read_tokens": cache_read_tokens,
        "output_tokens": output_tokens,
    }
    for name, value in counts.items():
        _check_count(name, value)
    _check_rate(nzd_per_usd)

    prompt = input_tokens + cache_write_5m_tokens + cache_write_1h_tokens
    prompt += cache_read_tokens
    rates = price.base
    if price.long_prompt is not None and prompt > LONG_PROMPT_THRESHOLD_TOKENS:
        rates = price.long_prompt

    with decimal.localcontext(_CONTEXT):
        unit = rates.input_usd_per_mtok
        usd = (
            input_tokens * unit
            + cache_write_5m_tokens * unit * price.cache_write_5m_multiplier
            + cache_write_1h_tokens * unit * price.cache_write_1h_multiplier
            + cache_read_tokens * unit * price.cache_read_multiplier
            + output_tokens * rates.output_usd_per_mtok
        )
        nzd = usd * nzd_per_usd
    return Cost(usd_micros=_round_up(usd), nzd_micros=_round_up(nzd))


def worst_case_cost(
    model: str, *, sent_chars: int, max_output_tokens: int, nzd_per_usd: Decimal
) -> Cost:
    """The most a request can cost: one input token per three characters, rounded
    up, plus the full output limit."""
    _price(model)
    _check_count("sent_chars", sent_chars)
    _check_count("max_output_tokens", max_output_tokens)
    return cost(
        model,
        input_tokens=-(-sent_chars // 3),
        cache_write_5m_tokens=0,
        cache_write_1h_tokens=0,
        cache_read_tokens=0,
        output_tokens=max_output_tokens,
        nzd_per_usd=nzd_per_usd,
    )
