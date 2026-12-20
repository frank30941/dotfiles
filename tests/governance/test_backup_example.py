# Copyright (c) 2026 frank30941
"""Test backup example isolation without executing code from the guide."""

import runpy
from pathlib import Path

import pytest
from hamcrest import assert_that, equal_to

ROOT = Path(__file__).resolve().parents[2]
module = runpy.run_path(str(ROOT / "lib/backup_example.py"))
extract = module["extract"]
START = module["START"]
END = module["END"]
BLOCK = "   ```zsh\n   python3 -IB - <<'PY'\n   print(\"fixture\")\n   PY\n   ```"
EXAMPLE = f"   {START}\n\n{BLOCK}\n\n   {END}"


def test_ignore_unrelated_heredocs() -> None:
    """A different Zsh example can occur on either side of the marked block."""
    other = BLOCK.replace("fixture", "other")
    fragment = extract(f"{other}\n{EXAMPLE}\n{other}")
    assert_that(fragment, equal_to("python3 -IB - <<'PY'\nprint(\"fixture\")\nPY"))


@pytest.mark.parametrize(
    "text",
    [
        BLOCK,
        EXAMPLE.replace(START, ""),
        EXAMPLE.replace(END, ""),
        f"{EXAMPLE}\n{EXAMPLE}",
        f"{START}\n{EXAMPLE}",
        f"{EXAMPLE}\n{END}",
        f"{END}\n\n{BLOCK}\n\n{START}",
        f"{START}\n\n{BLOCK}\n\n{BLOCK}\n\n{END}",
        EXAMPLE.replace("   PY\n", ""),
        EXAMPLE.replace("   print", "print"),
    ],
)
def test_ambiguous_or_incomplete_example(text: str) -> None:
    """Fail closed on missing, duplicated, reversed or malformed boundaries."""
    with pytest.raises(ValueError, match="backup example"):
        extract(text)
