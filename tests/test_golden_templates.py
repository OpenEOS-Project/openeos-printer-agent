"""Golden-file regression net: German template output must stay byte-identical.

The golden files in ``tests/golden/de`` were captured with ``tests/golden/capture.py``
before the currency work; ``test_de_golden_byte_identical`` pins them.

The Swiss (CHF) fixtures have no golden files; their tests assert on the rendered content.
"""

import json
import tempfile
from pathlib import Path
from typing import Any

import pytest

from src.template_engine import TemplateEngine
from tests.test_template_engine import MARKUP, printed_widths

GOLDEN = Path(__file__).parent / "golden"
PAYLOADS = GOLDEN / "payloads"
GOLDEN_DE = GOLDEN / "de"
WIDTHS = (32, 42, 48)

_PAYLOAD_TEMPLATES = {
    "receipt_de_vat": "receipt",
    "receipt_de_exempt": "receipt",
    "receipt_de_tokens": "receipt",
    "receipt_de_legacytax": "receipt",
    "refund_de": "refund_receipt",
    "order_ticket_de": "order_ticket",
}
_VARIANTS = ("nocurrency", "eur")

# (template name, payload file stem, columns)
GOLDEN_CASES: list[tuple[str, str, int]] = [
    (template, f"{name}_{variant}", cols)
    for name, template in _PAYLOAD_TEMPLATES.items()
    for variant in _VARIANTS
    for cols in WIDTHS
]


def golden_name(template: str, payload: str, columns: int) -> str:
    return f"{template}__{payload}__{columns}.txt"


def render_case(template: str, payload: str, columns: int) -> str:
    data: dict[str, Any] = json.loads((PAYLOADS / f"{payload}.json").read_text(encoding="utf-8"))
    data["columns"] = columns
    # Empty cache dir: cached server templates on the machine must never be picked up.
    with tempfile.TemporaryDirectory() as cache_dir:
        return TemplateEngine(cache_dir=Path(cache_dir)).render(template, data)


def _case_id(case: tuple[str, str, int]) -> str:
    template, payload, columns = case
    return f"{template}-{payload}-{columns}"


TOKENS_HEADER = "Bezahlt mit Wertmarken:"

# The agent's old receipt had no tokens block; the API's has. The goldens predate it,
# so the receipt_de_tokens cases compare with exactly this block cut out.
EXPECTED_TOKEN_BLOCKS: dict[int, list[str]] = {
    32: [
        TOKENS_HEADER,
        "2x  Getraenkemarke je   7,00 EUR",
        "    3,50 EUR",
        "1x  Essensmarke je 5,00 5,00 EUR",
        "    EUR",
    ],
    42: [
        TOKENS_HEADER,
        "2x  Getraenkemarke je 3,50 EUR    7,00 EUR",
        "1x  Essensmarke je 5,00 EUR       5,00 EUR",
    ],
    48: [
        TOKENS_HEADER,
        "2x  Getraenkemarke je 3,50 EUR          7,00 EUR",
        "1x  Essensmarke je 5,00 EUR             5,00 EUR",
    ],
}


def split_tokens_block(rendered: str) -> tuple[str, list[str]]:
    """Cut the contiguous tokens block (header up to the 'Zahlungsart:' line) out of a render.

    Strict: raises AssertionError when the header or the end of the block is missing.
    """
    lines = rendered.split("\n")
    assert TOKENS_HEADER in lines, "tokens block header missing"
    start = lines.index(TOKENS_HEADER)
    end = next((i for i in range(start, len(lines)) if lines[i].startswith("Zahlungsart: ")), None)
    assert end is not None, "tokens block is not followed by the payment line"
    return "\n".join(lines[:start] + lines[end:]), lines[start:end]


@pytest.mark.parametrize("template,payload,columns", GOLDEN_CASES, ids=[_case_id(c) for c in GOLDEN_CASES])
def test_de_golden_byte_identical(template: str, payload: str, columns: int) -> None:
    """Review Focus 1 / old-API proof: every ``_nocurrency`` case (a job queued by an old API,
    without currency, rounding_amount or tax_label) renders exactly as before the currency work,
    and so does every EUR case.
    """
    expected = (GOLDEN_DE / golden_name(template, payload, columns)).read_text(encoding="utf-8")
    rendered = render_case(template, payload, columns)
    if payload.startswith("receipt_de_tokens"):
        rendered, block = split_tokens_block(rendered)
        assert block == EXPECTED_TOKEN_BLOCKS[columns]
    assert rendered == expected


def test_split_tokens_block_is_strict() -> None:
    with pytest.raises(AssertionError):
        split_tokens_block("GESAMT: 1,00 EUR\nZahlungsart: Bar")


CH_FIXTURES = ("receipt_ch_registered", "receipt_ch_unregistered", "refund_ch", "order_ticket_ch")
_CH_TEMPLATES = {
    "receipt_ch_registered": "receipt",
    "receipt_ch_unregistered": "receipt",
    "refund_ch": "refund_receipt",
    "order_ticket_ch": "order_ticket",
}


def render_ch(payload: str, columns: int) -> str:
    return render_case(_CH_TEMPLATES[payload], payload, columns)


def plain_lines(rendered: str) -> list[str]:
    return [MARKUP.sub("", line).strip() for line in rendered.split("\n")]


@pytest.mark.parametrize("columns", WIDTHS)
def test_ch_registered_receipt(columns: int) -> None:
    rendered = render_ch("receipt_ch_registered", columns)
    lines = plain_lines(rendered)
    assert sum(line == "CHE-123.456.789 MWST" for line in lines) == 1
    label_1, label_2 = "enth. MWST 8.1% auf CHF 10.02:", "enth. MWST 2.6% auf CHF 2.33:"
    if columns >= 42:
        assert label_1 + "CHF 0.75".rjust(columns - len(label_1)) in lines
        assert label_2 + "CHF 0.06".rjust(columns - len(label_2)) in lines
    else:
        # Label plus amount does not fit: the amount moves to its own right-aligned line.
        # (plain_lines strips the right-alignment padding)
        assert [label_1, "CHF 0.75"] == lines[lines.index(label_1) :][:2]
        assert [label_2, "CHF 0.06"] == lines[lines.index(label_2) :][:2]
    total = next(i for i, line in enumerate(lines) if line.startswith("GESAMT:"))
    assert lines[total] == "GESAMT:" + "CHF 12.35".rjust(columns - 7)
    assert lines[total - 1] == "Rundung:" + "CHF -0.02".rjust(columns - 8)
    assert "19" not in rendered
    assert "EUR" not in rendered
    assert "MwSt" not in rendered


@pytest.mark.parametrize("columns", WIDTHS)
def test_ch_unregistered_receipt(columns: int) -> None:
    rendered = render_ch("receipt_ch_unregistered", columns)
    for marker in ("MWST", "MwSt", "UStG", "CHE-"):
        assert marker not in rendered
    lines = plain_lines(rendered)
    assert "Rabatt:" + "CHF -100.00".rjust(columns - 7) in lines
    assert "GESAMT:" + "CHF 12'345.60".rjust(columns - 7) in lines
    assert "Bezahlt: CHF 15'000.00" in lines
    assert "Rueckgeld: CHF 2'654.40" in lines
    assert "EUR" not in rendered


@pytest.mark.parametrize("columns", WIDTHS)
def test_ch_refund(columns: int) -> None:
    rendered = render_ch("refund_ch", columns)
    lines = plain_lines(rendered)
    assert sum(line == "CHE-123.456.789 MWST" for line in lines) == 1
    assert "ERSTATTET:" + "CHF -10'251.00".rjust(columns - 10) in lines
    assert "Pfand:" + "CHF -4.00".rjust(columns - 6) in lines
    # Long labels may wrap at a space, so compare on the re-joined text.
    joined = " ".join(" ".join(lines).split())
    assert "enth. MWST 8.1% auf CHF -10'239.00: CHF -767.22" in joined
    assert "enth. MWST 2.6% auf CHF -12.00: CHF -0.30" in joined
    # The API sends refund item totals negative: the item rows carry the sign.
    assert any(line.endswith("CHF -10'234.50") for line in lines)
    assert any(line.endswith("CHF -11.00") for line in lines)
    assert "EUR" not in rendered
    assert "MwSt" not in rendered


@pytest.mark.parametrize("columns", WIDTHS)
def test_ch_order_ticket(columns: int) -> None:
    rendered = render_ch("order_ticket_ch", columns)
    lines = plain_lines(rendered)
    total = next(i for i, line in enumerate(lines) if line.startswith("GESAMT:"))
    assert lines[total] == "GESAMT:" + "CHF 12'362.58".rjust(columns - 7)
    assert lines[total - 1] == "Rundung:" + "CHF -0.02".rjust(columns - 8)
    assert any(line.endswith("CHF 12'345.60") for line in lines)
    assert "EUR" not in rendered


@pytest.mark.parametrize("columns", WIDTHS)
@pytest.mark.parametrize("payload", CH_FIXTURES)
def test_ch_widths(payload: str, columns: int) -> None:
    """Review Focus 3: no printed line (BIG counts double) is wider than the paper."""
    too_wide = [(w, raw) for w, raw in printed_widths(render_ch(payload, columns)) if w > columns]
    assert not too_wide, too_wide


def test_golden_files_match_cases() -> None:
    on_disk = {p.name for p in GOLDEN_DE.glob("*.txt")}
    expected = {golden_name(*case) for case in GOLDEN_CASES}
    assert on_disk == expected
    de_payloads = {f"{n}_{v}" for n in _PAYLOAD_TEMPLATES for v in _VARIANTS}
    assert {p.stem for p in PAYLOADS.glob("*.json")} == de_payloads | set(CH_FIXTURES)


@pytest.mark.parametrize("columns", WIDTHS)
@pytest.mark.parametrize("rounding", [0, 0.0, "0.00", None])
@pytest.mark.parametrize(
    ("template", "payload"),
    [("receipt", "receipt_ch_registered"), ("order_ticket", "order_ticket_ch")],
)
def test_ch_no_rounding_row_without_cash_rounding(template: str, payload: str, rounding: Any, columns: int) -> None:
    """Only cash is rounded to CHF 0.05; card and online payments are charged exactly.

    The API then sends ``rounding_amount`` 0 (or, from older APIs, nothing): the receipt and the
    order ticket must not print a "Rundung" row, and the total is printed as sent, to the Rappen.
    """
    data: dict[str, Any] = json.loads((PAYLOADS / f"{payload}.json").read_text(encoding="utf-8"))
    data["columns"] = columns
    data["total"] = round(data["total"] - data["rounding_amount"], 2)
    if rounding is None:
        del data["rounding_amount"]
    else:
        data["rounding_amount"] = rounding
    if template == "receipt":
        data.update(payment_method="card", payment_label="Karte", paid_amount=data["total"], change=0)
    with tempfile.TemporaryDirectory() as cache_dir:
        rendered = TemplateEngine(cache_dir=Path(cache_dir)).render(template, data)
    lines = plain_lines(rendered)
    assert "Rundung" not in rendered
    expected_total = "CHF 12.37" if template == "receipt" else "CHF 12'362.60"
    assert "GESAMT:" + expected_total.rjust(columns - 7) in lines
