# Copyright (c) 2026 frank30941
"""Exercise policy loading in a temporary checkout and synthetic HOME."""

import hashlib
import json
import os
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pytest
from hamcrest import assert_that, equal_to, is_in, not_

ROOT = Path(__file__).resolve().parents[2]
load_policy = runpy.run_path(str(ROOT / "lib/pii/policy.py"))["load_policy"]
POLICY = (ROOT / "config/privacy/policy.toml").read_text()
EXAMPLE = (ROOT / "config/privacy/pii-rules.example.json").read_text()


class PolicyTest(unittest.TestCase):
    """Regression tests for policy."""

    def setUp(self) -> None:
        """Prepare an isolated fixture for each test."""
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

    def load(self) -> object:
        """Load the test policy with private matching enabled."""
        return load_policy(self.root, self.home, private=True)

    def write(self, data: str = EXAMPLE) -> None:
        """Write fixture content to the test repository."""
        self.file.write_text(data)
        self.file.chmod(0o600)

    def test_private_flag_controls_identifier_matching(self) -> None:
        """Only an explicit opt-in may match the same synthetic identifier."""
        self.write()
        data = b"Example Person"
        public = load_policy(self.root, self.home, private=False)
        private = load_policy(self.root, self.home, private=True)
        assert_that(public.private_hits(data), equal_to(set()))
        assert_that(private.private_hits(data), equal_to({("PII-003", 1)}))

    def test_opt_in(self) -> None:
        """Verify opt in."""
        with patch("os.open", wraps=os.open) as opened:
            policy = load_policy(self.root, self.home, private=False)
            assert_that(
                self.home,
                not_(is_in([call.args[0] for call in opened.call_args_list])),
            )
        assert_that(policy.private_hits(EXAMPLE.encode()), equal_to(set()))
        assert_that(policy.decision("PII-007"), equal_to("REVIEW"))
        assert_that(policy.decision("PII-009"), equal_to("BLOCK"))
        with pytest.raises(ValueError, match=r"^Invalid PII policy$"):
            policy.decision("PII-008")
        with pytest.raises(ValueError, match=r"^Invalid or unavailable PII policy$"):
            self.load()

    def test_optional_identifiers_require_a_safe_file(self) -> None:
        """Allow missing rules but reject redirected, unreadable or malformed ones."""
        self.file.parent.chmod(0o755)
        public = load_policy(self.root, self.home, private=None)
        assert_that(public.private_enabled, equal_to(obj=False))
        self.write()
        with pytest.raises(ValueError, match="Invalid or unavailable"):
            load_policy(self.root, self.home, private=None)
        self.file.parent.chmod(0o700)
        policy = load_policy(self.root, self.home, private=None)
        assert_that(policy.private_enabled, equal_to(obj=True))
        assert_that(policy.private_hits(b"DEMO-account"), equal_to({("PII-003", 1)}))
        self.file.chmod(0o644)
        with pytest.raises(ValueError, match="Invalid or unavailable"):
            load_policy(self.root, self.home, private=None)
        self.write("not json")
        with pytest.raises(ValueError, match="Invalid or unavailable"):
            load_policy(self.root, self.home, private=None)
        self.file.unlink()
        self.file.symlink_to(self.home / "missing")
        with pytest.raises(ValueError, match="Invalid or unavailable"):
            load_policy(self.root, self.home, private=None)

    def test_required_hooks_survive_missing_config(self) -> None:
        """Require rules for hooks even when the entire config is absent."""
        (self.home / ".dotfiles-pii-required").mkdir(mode=0o700)
        self.file.parent.rename(self.home / "moved")
        with pytest.raises(ValueError, match="Invalid or unavailable"):
            load_policy(self.root, self.home, private=None)
        public = load_policy(self.root, self.home, private=False)
        assert_that(public.private_enabled, equal_to(obj=False))
        self.file.parent.mkdir(mode=0o700)
        self.write()
        policy = load_policy(self.root, self.home, private=None)
        assert_that(policy.private_enabled, equal_to(obj=True))

    def test_disappearing_rules_do_not_disable_private_checks(self) -> None:
        """Fail closed if the private file disappears between stat and open."""
        self.write()
        original = os.open

        def disappear(name: str | Path, *args: object, **kwargs: object) -> int:
            if name == self.file.name:
                self.file.unlink()
            return original(name, *args, **kwargs)

        with (
            patch("os.open", side_effect=disappear),
            pytest.raises(ValueError, match="Invalid or unavailable"),
        ):
            load_policy(self.root, self.home, private=None)

    def test_replaced_rules_during_read_fail_closed(self) -> None:
        """An open descriptor must not hide a newer rules file at the same path."""
        self.write()
        original = os.read
        replacement = self.file.with_suffix(".new")
        replacement.write_text(EXAMPLE.replace("demo-account", "test-account"))
        replacement.chmod(0o600)

        def replace(fd: int, size: int) -> bytes:
            data = original(fd, size)
            if os.path.samestat(os.fstat(fd), self.file.stat()):
                replacement.replace(self.file)
            return data

        with (
            patch("os.read", side_effect=replace),
            pytest.raises(ValueError, match="Invalid or unavailable"),
        ):
            load_policy(self.root, self.home, private=None)

    def test_example(self) -> None:
        """Verify example."""
        self.write()
        policy = self.load()
        assert_that("demo-account", not_(is_in(repr(policy))))
        data = (
            b"DEMO-account Example Person\ndemo@example.invalid\n"
            b"Example Organization\n\xffdemo-host\nExample Person"
        )
        assert_that(
            policy.private_hits(data),
            equal_to(
                {
                    ("PII-003", 1),
                    ("PII-003", 2),
                    ("PII-006", 2),
                    ("PII-004", 3),
                    ("PII-006", 4),
                    ("PII-003", 5),
                },
            ),
        )

    def test_literals(self) -> None:
        """Verify literals."""
        self.write(
            json.dumps({"version": 1, "identifiers": {"names": ["A.*", "範例"]}}),
        )
        hits = self.load().private_hits("Alice\r\na.*\n範例".encode())
        assert_that(hits, equal_to({("PII-003", 2), ("PII-003", 3)}))

    def test_schema_and_redaction(self) -> None:
        """Verify schema and redaction."""
        for raw in (
            "",
            "x" * 65537,
            "[]",
            '{"version":1,"identifiers":{}}',
            EXAMPLE.replace('"version": 1', '"version": true'),
            EXAMPLE.replace('"version": 1', '"version": 1, "version": 1'),
            EXAMPLE.replace('"accounts"', '"private-value"'),
            EXAMPLE.replace('"accounts"', '"names"'),
            *(
                EXAMPLE.replace('["demo-account"]', value)
                for value in (
                    "[]",
                    '[" "]',
                    "[1]",
                    '"private-value"',
                    '["x\\ny"]',
                    "[NaN]",
                )
            ),
        ):
            self.write(raw)
            with pytest.raises(
                ValueError,
                match=r"^Invalid or unavailable PII policy$",
            ) as failure:
                self.load()
            assert_that("private-value", not_(is_in(str(failure.value))))

    def test_permissions(self) -> None:
        """Verify permissions."""
        self.write()
        with (
            patch("os.getuid", return_value=os.getuid() + 1),
            pytest.raises(ValueError, match=r"^Invalid or unavailable PII policy$"),
        ):
            self.load()
        self.file.parent.chmod(0o755)
        with pytest.raises(ValueError, match=r"^Invalid or unavailable PII policy$"):
            self.load()
        self.file.parent.chmod(0o700)
        self.file.chmod(0o640)
        with pytest.raises(ValueError, match=r"^Invalid or unavailable PII policy$"):
            self.load()

    def test_links(self) -> None:
        """Verify links."""
        self.write()
        other = self.file.rename(self.home / "other")
        self.file.symlink_to(other)
        with pytest.raises(ValueError, match=r"^Invalid or unavailable PII policy$"):
            self.load()
        self.file.unlink()
        self.file.hardlink_to(other)
        with pytest.raises(ValueError, match=r"^Invalid or unavailable PII policy$"):
            self.load()
        other.unlink()
        directory = self.file.parent.rename(self.home / "moved")
        self.file.parent.symlink_to(directory)
        with pytest.raises(ValueError, match=r"^Invalid or unavailable PII policy$"):
            self.load()

    def test_no_policy_downgrade(self) -> None:
        """Verify no policy downgrade."""
        for changed in (
            POLICY.replace("PII-001", "PII-008"),
            POLICY.replace("BLOCK", "ALLOW"),
            POLICY.replace("BLOCK", "REVIEW"),
            POLICY.replace('PII-009 = "BLOCK"', ""),
            POLICY.replace('PII-003 = "BLOCK"', 'PII-003 = "REVIEW"'),
        ):
            self.policy.write_text(changed)
            with pytest.raises(
                ValueError,
                match=r"^Invalid or unavailable PII policy$",
            ):
                load_policy(self.root, self.home, private=False)

    def test_precise_exception(self) -> None:
        """Verify precise exception."""
        digest = hashlib.sha256(b"fixture").hexdigest()
        entry = f"""
[[exceptions]]
rule = "PII-001"
path = "docs/example.md"
sha256 = "{digest}"
reason = "Synthetic fixture"
"""
        self.policy.write_text(POLICY + entry)
        check = load_policy(self.root, self.home, private=False).excepted
        for rule, path, content, expected in (
            ("PII-001", "docs/example.md", b"fixture", True),
            ("PII-002", "docs/example.md", b"fixture", False),
            ("PII-001", "example.md", b"fixture", False),
            ("PII-001", "docs/example.md", b"fixture ", False),
        ):
            assert_that(check(rule, path, content), equal_to(expected))
        for old, new in (
            ("PII-001", "PII-009"),
            ("PII-001", "PII-003"),
            ("PII-001", "PII-004"),
            ("PII-001", "PII-006"),
            ("docs", ".."),
            ("docs", "/docs"),
            ("docs", "*"),
            (digest, "bad"),
            ("Synthetic fixture", " "),
            ("reason", "comment"),
        ):
            self.policy.write_text(POLICY + entry.replace(old, new))
            with pytest.raises(
                ValueError,
                match=r"^Invalid or unavailable PII policy$",
            ):
                load_policy(self.root, self.home, private=False)


if __name__ == "__main__":
    unittest.main()
