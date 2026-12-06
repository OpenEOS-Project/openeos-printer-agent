"""Locale-aware money formatting for receipt templates (ASCII output only)."""

from typing import Union


def format_money(
    value: Union[float, int, str],
    *,
    symbol: str = "EUR",
    decimal_sep: str = ",",
    group_sep: str = ".",
    symbol_first: bool = False,
    decimals: int = 2,
) -> str:
    """Format an amount with the given separators and currency symbol.

    The absolute value is formatted with Python's float formatting, then the
    separators are swapped in. A leading ``-`` is put on the number (not the
    symbol) only when the rounded result is non-zero, so -0.001 prints as zero.
    Non-numeric input is returned as ``str(value)``.
    """
    try:
        num = float(value)
    except (ValueError, TypeError):
        return str(value)
    formatted = f"{abs(num):,.{decimals}f}"
    is_zero = formatted.replace("0", "").strip(",.") == ""
    formatted = formatted.replace(",", "\0").replace(".", decimal_sep).replace("\0", group_sep)
    if num < 0 and not is_zero:
        formatted = "-" + formatted
    return f"{symbol} {formatted}" if symbol_first else f"{formatted} {symbol}"
