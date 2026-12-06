from src.money_format import format_money


def test_german_defaults():
    assert format_money(10.5) == "10,50 EUR"
    assert format_money(1234.56) == "1.234,56 EUR"
    assert format_money(0) == "0,00 EUR"
    assert format_money(-3.6) == "-3,60 EUR"


def test_chf_style():
    kwargs = {"symbol": "CHF", "decimal_sep": ".", "group_sep": "'", "symbol_first": True}
    assert format_money(1234.5, **kwargs) == "CHF 1'234.50"
    assert format_money(-3.6, **kwargs) == "CHF -3.60"


def test_negative_zero_has_no_sign():
    assert format_money(-0.001) == "0,00 EUR"


def test_numeric_string_and_decimals():
    assert format_money("12.5") == "12,50 EUR"
    assert format_money(1234.5, decimals=0) == "1.234 EUR"


def test_non_numeric_returns_str():
    assert format_money("abc") == "abc"
