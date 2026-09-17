from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any


def round2(value: float) -> float:
    quantized = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return float(quantized)


def parse_loose_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)) and value == value:  # not NaN
        return float(value)
    if not isinstance(value, str):
        return None

    trimmed = value.strip().replace(" ", "").replace("$", "")
    if not trimmed:
        return None

    has_comma = "," in trimmed
    has_dot = "." in trimmed
    if has_comma and has_dot:
        last_comma = trimmed.rfind(",")
        last_dot = trimmed.rfind(".")
        if last_comma > last_dot:
            normalized = trimmed.replace(".", "").replace(",", ".")
        else:
            normalized = trimmed.replace(",", "")
    elif has_comma:
        normalized = trimmed.replace(",", ".")
    else:
        normalized = trimmed

    try:
        parsed = float(normalized)
    except ValueError:
        return None
    return parsed


def format_money(value: float) -> str:
    sign = "-" if value < 0 else ""
    absolute = abs(round2(value))
    formatted = f"{absolute:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{sign}${formatted}"


def format_hours(value: float, separator: str = ".") -> str:
    text = f"{round2(value):.2f}"
    return text.replace(".", ",") if separator == "," else text


def sum_amounts(values: list[float]) -> float:
    total = Decimal("0.00")
    for value in values:
        total += Decimal(str(round2(value)))
    return float(total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
