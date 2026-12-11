"""Regenerate the German golden files: ``python tests/golden/capture.py [OUTPUT_DIR]`` from the repo root.

Only run this on code whose German output is known to be correct; the golden
files are the reference that ``tests/test_golden_templates.py`` compares against.
The ``receipt_de_tokens`` cases are written with the tokens block cut out, exactly as the test compares them.
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from tests.test_golden_templates import (  # noqa: E402
    GOLDEN_CASES,
    GOLDEN_DE,
    golden_name,
    render_case,
    split_tokens_block,
)


def main(out_dir: Path = GOLDEN_DE) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for template, payload, columns in GOLDEN_CASES:
        text = render_case(template, payload, columns)
        if payload.startswith("receipt_de_tokens"):
            text, _ = split_tokens_block(text)
        (out_dir / golden_name(template, payload, columns)).write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {len(GOLDEN_CASES)} golden files to {out_dir}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else GOLDEN_DE)
