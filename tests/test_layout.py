# Copyright (c) 2026 frank30941
"""Verify canonical Git templates without inspecting host files."""

from pathlib import Path

import pytest
from hamcrest import assert_that

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "entry",
    [
        "config/git/personal.conf",
        "config/git/public.conf",
        "config/git/work.conf",
        "config/git/ssh-github.conf",
    ],
)
def test_config_template(entry: str) -> None:
    """Keep each public template self-contained in the checkout."""
    template = ROOT / entry
    assert_that(template.is_file(), "Missing template")
    assert_that(not template.is_symlink(), "Unexpected link")
