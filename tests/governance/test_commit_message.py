# Copyright (c) 2026 frank30941
"""Commit-message validation uses synthetic text only."""

import runpy
import sys
import tempfile
import unittest
from pathlib import Path

from hamcrest import assert_that, equal_to, is_in, none, not_

run_process = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fixture_process.py"),
)["run_process"]

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "bin/check-commit-message"
validate = runpy.run_path(str(SCRIPT))["validate"]


class CommitMessageTests(unittest.TestCase):
    """Regression tests for commit message."""

    def test_valid_subjects_and_body(self) -> None:
        """Verify valid subjects and body."""
        for message in (
            "🐛 Fix metadata detection",
            "⬆️ Upgrade OpenWiki to 0.9.0",
            "♻ Refactor checks",
            "✨ Add doctor\n\nValidate with fixtures.\n",
        ):
            with self.subTest(message=message):
                assert_that(validate(message), none())

    def test_missing_or_extra_emoji(self) -> None:
        """Verify missing or extra emoji."""
        for message in (
            "",
            "Fix metadata",
            ":bug: Fix metadata",
            "🐛 📝 Fix metadata",
            "🦄 Fix metadata",
        ):
            with self.subTest(message=message):
                assert_that(validate(message), not_(none()))

    def test_prefixes_scopes_and_spacing(self) -> None:
        """Verify prefixes scopes and spacing."""
        for message in (
            "🐛 fix: Fix metadata",
            "🐛 fix(core): Fix metadata",
            "🐛 (core): Fix metadata",
            "🐛  Fix metadata",
            "🐛 Fix metadata ",
            "🐛 ",
            "🐛 修正 metadata",
            "🐛 Fix metadata\nBody without blank line",
        ):
            with self.subTest(message=message):
                assert_that(validate(message), not_(none()))

    def test_cli_exit_codes_and_no_message_echo(self) -> None:
        """Verify cli exit codes and no message echo."""
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "message"
            for text, status in (
                ("🐛 Fix metadata", 0),
                ("PRIVATE_SENTINEL", 1),
                (None, 2),
            ):
                if text is None:
                    file.unlink()
                else:
                    file.write_text(text)
                result = run_process(
                    [sys.executable, "-I", "-B", str(SCRIPT), str(file)],
                    check=False,
                    capture_output=True,
                    text=True,
                )
                assert_that(result.returncode, equal_to(status))
                assert_that(
                    "PRIVATE_SENTINEL",
                    not_(is_in(result.stdout + result.stderr)),
                )
                if text is not None:
                    assert_that(file.read_text(), equal_to(text))


if __name__ == "__main__":
    unittest.main()
