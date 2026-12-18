"""The price table and the cost functions. All figures are invented test inputs."""

import ast
import decimal
import sys
from dataclasses import FrozenInstanceError
from datetime import date
from decimal import Decimal

import pytest

from conftest import SRC, imported_names
from miles.ai import pricing
from miles.ai.pricing import (
    PRICES,
    PRICES_AS_OF,
    Cost,
    UnknownModel,
    cost,
    worst_case_cost,
)

HAIKU = "claude-haiku-5-5"
SONNET = "claude-sonnet-5-5"
RATE = Decimal("1.80")
KINDS = (
    "input_tokens",
    "cache_write_5m_tokens",
    "cache_write_1h_tokens",
    "cache_read_tokens",
    "output_tokens",
)


def _cost(model: str, rate: Decimal = RATE, **counts: int) -> Cost:
    return cost(
        model, **{kind: counts.get(kind, 0) for kind in KINDS}, nzd_per_usd=rate
    )


# The table


def test_table_has_exactly_the_two_models() -> None:
    assert set(PRICES) == {HAIKU, SONNET}
    assert PRICES_AS_OF == date(2026, 12, 17)


def test_haiku_prices() -> None:
    price = PRICES[HAIKU]
    assert price.base.input_usd_per_mtok == Decimal("0.10")
    assert price.base.output_usd_per_mtok == Decimal("0.50")
    assert price.long_prompt is not None
    assert price.long_prompt.input_usd_per_mtok == Decimal("0.50")
    assert price.long_prompt.output_usd_per_mtok == Decimal("2.50")
    assert price.cache_read_multiplier == Decimal("0.1")
    assert price.cache_write_5m_multiplier == Decimal("1.25")
    assert price.cache_write_1h_multiplier == Decimal("2")


def test_sonnet_prices() -> None:
    price = PRICES[SONNET]
    assert price.base.input_usd_per_mtok == Decimal("2.00")
    assert price.base.output_usd_per_mtok == Decimal("10.00")
    assert price.long_prompt is None
    assert price.cache_read_multiplier == Decimal("0.05")
    assert price.cache_write_5m_multiplier == Decimal("1.25")
    assert price.cache_write_1h_multiplier == Decimal("2")


def test_table_is_read_only() -> None:
    with pytest.raises(TypeError):
        PRICES["claude-free"] = PRICES[HAIKU]  # type: ignore[index]
    with pytest.raises(FrozenInstanceError):
        PRICES[HAIKU].cache_read_multiplier = Decimal(0)  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        PRICES[HAIKU].base.input_usd_per_mtok = Decimal(0)  # type: ignore[misc]


def test_no_float_in_the_table() -> None:
    for price in PRICES.values():
        rates = [price.base, *([price.long_prompt] if price.long_prompt else [])]
        values = [
            price.cache_read_multiplier,
            price.cache_write_5m_multiplier,
            price.cache_write_1h_multiplier,
            *(r.input_usd_per_mtok for r in rates),
            *(r.output_usd_per_mtok for r in rates),
        ]
        assert all(type(value) is Decimal for value in values)


def test_pricing_imports_only_the_standard_library() -> None:
    path = SRC / "miles" / "ai" / "pricing.py"
    tops = {name.split(".")[0] for name in imported_names(path)}
    assert tops <= set(sys.stdlib_module_names)
    tree = ast.parse(path.read_text(encoding="utf-8"))
    floats = [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, float)
    ]
    assert floats == []


# Worked examples


@pytest.mark.parametrize(
    ("model", "counts", "usd", "nzd"),
    [
        (HAIKU, {"input_tokens": 1_000, "output_tokens": 500}, 350, 630),
        (HAIKU, {"input_tokens": 1}, 1, 1),
        (HAIKU, {"input_tokens": 100_000}, 10_000, 18_000),
        (HAIKU, {"input_tokens": 100_001}, 50_001, 90_001),
        (HAIKU, {"input_tokens": 100_001, "output_tokens": 1_000}, 52_501, 94_501),
        (
            HAIKU,
            {
                "input_tokens": 40_000,
                "cache_write_5m_tokens": 30_000,
                "cache_read_tokens": 30_001,
            },
            40_251,
            72_451,
        ),
        (HAIKU, dict.fromkeys(KINDS, 1_000), 935, 1_683),
        (SONNET, dict.fromkeys(KINDS, 1_000), 18_600, 33_480),
        (SONNET, {"input_tokens": 200_000}, 400_000, 720_000),
        (HAIKU, {}, 0, 0),
        (SONNET, {}, 0, 0),
    ],
)
def test_worked_examples(
    model: str, counts: dict[str, int], usd: int, nzd: int
) -> None:
    assert _cost(model, **counts) == Cost(usd_micros=usd, nzd_micros=nzd)


@pytest.mark.parametrize(
    ("model", "kind", "usd_per_1000"),
    [
        (HAIKU, "input_tokens", 100),
        (HAIKU, "cache_write_5m_tokens", 125),
        (HAIKU, "cache_write_1h_tokens", 200),
        (HAIKU, "cache_read_tokens", 10),
        (HAIKU, "output_tokens", 500),
        (SONNET, "input_tokens", 2_000),
        (SONNET, "cache_write_5m_tokens", 2_500),
        (SONNET, "cache_write_1h_tokens", 4_000),
        (SONNET, "cache_read_tokens", 100),
        (SONNET, "output_tokens", 10_000),
    ],
)
def test_each_kind_on_its_own(model: str, kind: str, usd_per_1000: int) -> None:
    result = _cost(model, rate=Decimal(2), **{kind: 1_000})
    assert result == Cost(usd_micros=usd_per_1000, nzd_micros=2 * usd_per_1000)


# The tier


def _output_price(**prompt: int) -> int:
    """USD micros that 1,000 output tokens add to a Haiku request with this prompt."""
    with_output = _cost(HAIKU, **prompt, output_tokens=1_000).usd_micros
    return with_output - _cost(HAIKU, **prompt).usd_micros


@pytest.mark.parametrize("kind", KINDS[:4])
def test_haiku_tier_counts_every_input_side_kind(kind: str) -> None:
    other = "input_tokens" if kind == "cache_read_tokens" else "cache_read_tokens"
    # 1,000 output tokens cost 500 in the lower tier and 2,500 in the higher one.
    assert _output_price(**{other: 99_999, kind: 1}) == 500
    assert _output_price(**{other: 100_000, kind: 1}) == 2_500


def test_output_does_not_count_towards_the_prompt() -> None:
    assert _cost(HAIKU, input_tokens=100_000, output_tokens=50_000).usd_micros == (
        10_000 + 25_000
    )


def test_sonnet_has_no_tier() -> None:
    assert _cost(SONNET, input_tokens=100_001).usd_micros == 200_002


# Rounding and exactness


def test_nzd_comes_from_the_exact_usd_figure() -> None:
    # 0.1 USD micros: rounding USD first would give 1 * 1.80 -> 2 NZD micros.
    assert _cost(HAIKU, input_tokens=1) == Cost(usd_micros=1, nzd_micros=1)


def test_large_counts_and_a_long_rate_stay_exact() -> None:
    rate = Decimal("1.7391")
    result = _cost(SONNET, rate=rate, input_tokens=3_000_000_001, output_tokens=7)
    exact_usd = Decimal(3_000_000_001) * 2 + 7 * 10
    assert result.usd_micros == int(exact_usd)
    # 6,000,000,072 * 1.7391 = 10,434,600,125.2152 -> rounded up
    assert result.nzd_micros == 10_434_600_126


def test_ambient_precision_does_not_matter() -> None:
    normal = _cost(HAIKU, rate=Decimal("1.7391"), **dict.fromkeys(KINDS, 123_457))
    with decimal.localcontext() as context:
        context.prec = 2
        context.rounding = decimal.ROUND_FLOOR
        tiny = _cost(HAIKU, rate=Decimal("1.7391"), **dict.fromkeys(KINDS, 123_457))
    assert tiny == normal


# Worst case


@pytest.mark.parametrize(("chars", "tokens"), [(0, 0), (1, 1), (3, 1), (4, 2)])
def test_worst_case_rounds_characters_up_to_tokens(chars: int, tokens: int) -> None:
    result = worst_case_cost(
        SONNET, sent_chars=chars, max_output_tokens=0, nzd_per_usd=RATE
    )
    assert result == _cost(SONNET, input_tokens=tokens)


def test_worst_case_counts_the_full_output_limit() -> None:
    result = worst_case_cost(
        HAIKU, sent_chars=10, max_output_tokens=2_000, nzd_per_usd=RATE
    )
    assert result == Cost(usd_micros=1_001, nzd_micros=1_801)


def test_worst_case_crosses_into_haiku_higher_tier() -> None:
    result = worst_case_cost(
        HAIKU, sent_chars=300_003, max_output_tokens=2_000, nzd_per_usd=RATE
    )
    assert result == Cost(usd_micros=55_001, nzd_micros=99_001)


# Bad input


@pytest.mark.parametrize(
    "model", ["claude-haiku-4-5", "claude-haiku-5-5-20261201", "", "CLAUDE-HAIKU-5-5"]
)
def test_unknown_model_from_both_functions(model: str) -> None:
    with pytest.raises(UnknownModel) as raised:
        _cost(model, input_tokens=1)
    assert raised.value.model == model
    with pytest.raises(UnknownModel):
        worst_case_cost(model, sent_chars=1, max_output_tokens=1, nzd_per_usd=RATE)


def test_unknown_model_is_checked_first() -> None:
    with pytest.raises(UnknownModel):
        _cost("nope", rate=Decimal(-1), input_tokens=-1)
    with pytest.raises(UnknownModel):
        worst_case_cost("nope", sent_chars=-1, max_output_tokens=-1, nzd_per_usd=1.8)  # type: ignore[arg-type]


@pytest.mark.parametrize("kind", KINDS)
def test_negative_count_is_refused(kind: str) -> None:
    with pytest.raises(ValueError):
        _cost(HAIKU, **{kind: -1})


@pytest.mark.parametrize("kind", KINDS)
def test_non_int_count_is_refused(kind: str) -> None:
    with pytest.raises(TypeError):
        _cost(HAIKU, **{kind: 1.0})  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        _cost(HAIKU, **{kind: True})


@pytest.mark.parametrize(
    "counts",
    [
        {"sent_chars": -1, "max_output_tokens": 0},
        {"sent_chars": 0, "max_output_tokens": -1},
    ],
)
def test_worst_case_negative_is_refused(counts: dict[str, int]) -> None:
    with pytest.raises(ValueError):
        worst_case_cost(HAIKU, **counts, nzd_per_usd=RATE)


@pytest.mark.parametrize(
    "rate", [Decimal(0), Decimal("-1.8"), Decimal("NaN"), Decimal("Infinity")]
)
def test_rate_must_be_above_zero(rate: Decimal) -> None:
    with pytest.raises(ValueError):
        _cost(HAIKU, rate=rate, input_tokens=1)


@pytest.mark.parametrize("rate", [1.8, 2, "1.80"])
def test_rate_must_be_a_decimal(rate: object) -> None:
    with pytest.raises(TypeError):
        _cost(HAIKU, rate=rate, input_tokens=1)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        worst_case_cost(HAIKU, sent_chars=1, max_output_tokens=1, nzd_per_usd=rate)  # type: ignore[arg-type]


def test_module_has_no_settings_dependency() -> None:
    assert not hasattr(pricing, "Settings")
    assert not hasattr(pricing, "load_settings")
