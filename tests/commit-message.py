#!/usr/bin/env python3
"""Commit-message validation uses synthetic text only."""
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'bin/check-commit-message'
validate = runpy.run_path(str(SCRIPT))['validate']


class CommitMessageTests(unittest.TestCase):
    def test_valid_subjects_and_body(self):
        for message in ('🐛 Fix metadata detection', '⬆️ Upgrade OpenWiki to 0.9.0',
                        '♻ Refactor checks', '✨ Add doctor\n\nValidate with fixtures.\n'):
            with self.subTest(message=message):
                self.assertIsNone(validate(message))

    def test_missing_or_extra_emoji(self):
        for message in ('', 'Fix metadata', ':bug: Fix metadata', '🐛 📝 Fix metadata', '🦄 Fix metadata'):
            with self.subTest(message=message):
                self.assertIsNotNone(validate(message))

    def test_prefixes_scopes_and_spacing(self):
        for message in ('🐛 fix: Fix metadata', '🐛 fix(core): Fix metadata',
                        '🐛 (core): Fix metadata', '🐛  Fix metadata', '🐛 Fix metadata ',
                        '🐛 ', '🐛 修正 metadata', '🐛 Fix metadata\nBody without blank line'):
            with self.subTest(message=message):
                self.assertIsNotNone(validate(message))

    def test_cli_exit_codes_and_no_message_echo(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'message'
            for text, status in [('🐛 Fix metadata', 0), ('PRIVATE_SENTINEL', 1)]:
                file.write_text(text)
                result = subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), str(file)],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, status)
                self.assertNotIn('PRIVATE_SENTINEL', result.stdout + result.stderr)
                self.assertEqual(file.read_text(), text)
            file.unlink()
            result = subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), str(file)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)


if __name__ == '__main__':
    unittest.main()
