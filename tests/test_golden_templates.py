"""Golden-file regression net: German template output must stay byte-identical.

The golden files in ``tests/golden/de`` were captured with ``tests/golden/capture.py``
before the currency work; ``test_de_golden_byte_identical`` pins them.
"""

import json
import tempfile
from pathlib import Path
from typing import Any

import pytest

from src.template_engine import TemplateEngine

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


@pytest.mark.parametrize("template,payload,columns", GOLDEN_CASES, ids=[_case_id(c) for c in GOLDEN_CASES])
def test_de_golden_byte_identical(template: str, payload: str, columns: int) -> None:
    expected = (GOLDEN_DE / golden_name(template, payload, columns)).read_text(encoding="utf-8")
    assert render_case(template, payload, columns) == expected


def test_golden_files_match_cases() -> None:
    on_disk = {p.name for p in GOLDEN_DE.glob("*.txt")}
    expected = {golden_name(*case) for case in GOLDEN_CASES}
    assert on_disk == expected
    assert {p.stem for p in PAYLOADS.glob("*.json")} == {f"{n}_{v}" for n in _PAYLOAD_TEMPLATES for v in _VARIANTS}
