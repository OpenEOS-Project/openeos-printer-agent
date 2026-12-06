"""Regenerate the German golden files: ``python tests/golden/capture.py`` from the repo root.

Only run this on code whose German output is known to be correct; the golden
files are the reference that ``tests/test_golden_templates.py`` compares against.
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from tests.test_golden_templates import GOLDEN_CASES, GOLDEN_DE, golden_name, render_case  # noqa: E402


def main() -> None:
    GOLDEN_DE.mkdir(parents=True, exist_ok=True)
    for template, payload, columns in GOLDEN_CASES:
        text = render_case(template, payload, columns)
        (GOLDEN_DE / golden_name(template, payload, columns)).write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {len(GOLDEN_CASES)} golden files to {GOLDEN_DE}")


if __name__ == "__main__":
    main()
