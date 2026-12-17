"""Exercise policy loading in a temporary checkout and synthetic HOME."""

import hashlib
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
load_policy = runpy.run_path(str(ROOT / "bin/pii_policy.py"))["load_policy"]
POLICY = (ROOT / "config/privacy/policy.toml").read_text()
EXAMPLE = (ROOT / "config/privacy/pii-rules.example.json").read_text()


class PolicyTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "repo"
        self.home = Path(temp.name) / "home"
        self.policy = self.root / "config/privacy/policy.toml"
        self.policy.parent.mkdir(parents=True)
        self.policy.write_text(POLICY)
        self.file = self.home / ".config/dotfiles/pii-rules.json"
        self.file.parent.mkdir(parents=True)
        self.file.parent.chmod(0o700)

    def load(self):
        return load_policy(self.root, self.home, True)

    def write(self, data=EXAMPLE):
        self.file.write_text(data)
        self.file.chmod(0o600)

    def test_opt_in(self):
        with patch("os.open", wraps=os.open) as opened:
            policy = load_policy(self.root, self.home, False)
            self.assertNotIn(self.home, [call.args[0] for call in opened.call_args_list])
        self.assertEqual(policy.private_hits(EXAMPLE.encode()), set())
        self.assertEqual(policy.decision("PII-007"), "REVIEW")
        self.assertEqual(policy.decision("PII-009"), "BLOCK")
        self.assertRaises(ValueError, policy.decision, "PII-008")
        self.assertRaises(ValueError, self.load)

    def test_example(self):
        self.write()
        policy = self.load()
        self.assertNotIn("demo-account", repr(policy))
        data = (b"DEMO-account Example Person\ndemo@example.invalid\n"
                b"Example Organization\n\xffdemo-host\nExample Person")
        self.assertEqual(policy.private_hits(data), {
            ("PII-003", 1), ("PII-003", 2), ("PII-006", 2),
            ("PII-004", 3), ("PII-006", 4), ("PII-003", 5),
        })

    def test_literals(self):
        self.write(json.dumps({"version": 1, "identifiers": {"names": ["A.*", "範例"]}}))
        hits = self.load().private_hits("Alice\r\na.*\n範例".encode())
        self.assertEqual(hits, {("PII-003", 2), ("PII-003", 3)})

    def test_schema_and_redaction(self):
        for raw in (
            "", "x" * 65537, "[]", '{"version":1,"identifiers":{}}',
            EXAMPLE.replace('"version": 1', '"version": true'),
            EXAMPLE.replace('"version": 1', '"version": 1, "version": 1'),
            EXAMPLE.replace('"accounts"', '"private-value"'),
            EXAMPLE.replace('"accounts"', '"names"'),
            *(EXAMPLE.replace('["demo-account"]', value)
              for value in ('[]', '[" "]', '[1]', '"private-value"', '["x\\ny"]', '[NaN]')),
        ):
            self.write(raw)
            with self.assertRaises(ValueError) as failure:
                self.load()
            self.assertNotIn("private-value", str(failure.exception))

    def test_permissions(self):
        self.write()
        with patch("os.getuid", return_value=os.getuid() + 1):
            self.assertRaises(ValueError, self.load)
        self.file.parent.chmod(0o755)
        self.assertRaises(ValueError, self.load)
        self.file.parent.chmod(0o700)
        self.file.chmod(0o640)
        self.assertRaises(ValueError, self.load)

    def test_links(self):
        self.write()
        other = self.file.rename(self.home / "other")
        self.file.symlink_to(other)
        self.assertRaises(ValueError, self.load)
        self.file.unlink()
        self.file.hardlink_to(other)
        self.assertRaises(ValueError, self.load)
        other.unlink()
        directory = self.file.parent.rename(self.home / "moved")
        self.file.parent.symlink_to(directory)
        self.assertRaises(ValueError, self.load)

    def test_no_policy_downgrade(self):
        for changed in (
            POLICY.replace("PII-001", "PII-008"),
            POLICY.replace("BLOCK", "ALLOW"),
            POLICY.replace("BLOCK", "REVIEW"),
            POLICY.replace('PII-009 = "BLOCK"', ""),
            POLICY.replace('PII-003 = "BLOCK"', 'PII-003 = "REVIEW"'),
        ):
            self.policy.write_text(changed)
            self.assertRaises(ValueError, load_policy, self.root, self.home, False)

    def test_precise_exception(self):
        digest = hashlib.sha256(b"fixture").hexdigest()
        entry = f"""
[[exceptions]]
rule = "PII-001"
path = "docs/example.md"
sha256 = "{digest}"
reason = "Synthetic fixture"
"""
        self.policy.write_text(POLICY + entry)
        check = load_policy(self.root, self.home, False).excepted
        self.assertTrue(check("PII-001", "docs/example.md", b"fixture"))
        self.assertFalse(check("PII-002", "docs/example.md", b"fixture"))
        self.assertFalse(check("PII-001", "example.md", b"fixture"))
        self.assertFalse(check("PII-001", "docs/example.md", b"fixture "))
        for old, new in (
            ("PII-001", "PII-009"), ("PII-001", "PII-003"), ("PII-001", "PII-004"),
            ("PII-001", "PII-006"), ("docs", ".."), ("docs", "/docs"), ("docs", "*"),
            (digest, "bad"), ("Synthetic fixture", " "), ("reason", "comment"),
        ):
            self.policy.write_text(POLICY + entry.replace(old, new))
            self.assertRaises(ValueError, load_policy, self.root, self.home, False)


if __name__ == "__main__":
    unittest.main()
