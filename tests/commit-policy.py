# Copyright (c) 2026 frank30941
"""Check staged policy in temporary Git repos, without installing tools."""

import runpy
import sys
import tempfile
import unittest
from pathlib import Path

from hamcrest import assert_that, equal_to, is_in

process_api = runpy.run_path(
    str(Path(__file__).resolve().with_name("fixture_process.py")),
)
run_process = process_api["run_process"]
check_output = process_api["check_output"]

ROOT = Path(__file__).resolve().parents[1]
PIN = (
    '[tools]\nexample = { version = "1.2.3", checksum = "sha256:' + "ab" * 32 + '" }\n'
)


class CommitPolicyTests(unittest.TestCase):
    """Regression tests for commit policy."""

    def setUp(self) -> None:
        """Prepare an isolated fixture for each test."""
        self.tmp = tempfile.TemporaryDirectory(prefix="dotfiles-policy-test-")
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.env = {
            "HOME": str(self.repo),
            "PATH": "/usr/bin:/bin",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "TMPDIR": tempfile.gettempdir(),
        }
        self.git("init", "-q")
        self.git("config", "user.name", "Policy test")
        self.git("config", "user.email", "policy@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.write("bin/dotfiles", "FILES = {'home.nix'}\n", stage=True)
        self.write("nix/home.nix", "{}\n", stage=True)
        self.write("mise/tools.toml", PIN, stage=True)
        self.git("commit", "-qm", "baseline")

    def git(self, *args: str | Path) -> bytes:
        """Run Git and return its captured output."""
        return check_output(
            ["/usr/bin/git", *args],
            cwd=self.repo,
            env=self.env,
        )

    def write(self, name: str, text: str, *, stage: bool = False) -> None:
        """Write fixture content to the test repository."""
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        if stage:
            self.git("add", "--", name)

    def policy(self, *, ok: bool = True, message: str = "") -> None:
        """Check the staged policy result and diagnostic text."""
        before = self.git("status", "--porcelain")
        result = run_process(
            [sys.executable, "-B", str(ROOT / "bin/check-supply-chain")],
            check=False,
            cwd=self.repo,
            env=self.env,
            capture_output=True,
            text=True,
        )
        assert_that(
            result.returncode,
            equal_to(0 if ok else 1),
            str(result.stdout + result.stderr),
        )
        assert_that(message, is_in(result.stdout + result.stderr))
        assert_that(self.git("status", "--porcelain"), equal_to(before))

    def test_normal_commit_ignores_unstaged_and_untracked_drafts(self) -> None:
        """Verify normal commit ignores unstaged and untracked drafts."""
        self.write("README.md", "docs update\n", stage=True)
        self.write("mise/tools.toml", '[tools]\nexample = "latest"\n')
        self.write("nix/untracked.nix", "draft")
        self.policy()

    def test_staged_floating_version_cannot_hide_behind_worktree_pin(self) -> None:
        """Verify staged floating version cannot hide behind worktree pin."""
        self.write("mise/tools.toml", PIN.replace("1.2.3", "lts"), stage=True)
        self.write("mise/tools.toml", PIN)
        self.policy(ok=False, message="example")

    def test_empty_version_array_is_rejected(self) -> None:
        """Verify empty version array is rejected."""
        self.write("mise/tools.toml", "[tools]\nexample = []\n", stage=True)
        self.policy(ok=False, message="example")

    def test_checksum_removal_or_empty_value_is_rejected(self) -> None:
        """Verify checksum removal or empty value is rejected."""
        for declaration in ('"1.2.4"', '{ version = "1.2.4", checksum = "" }'):
            with self.subTest(declaration=declaration):
                self.write(
                    "mise/tools.toml",
                    "[tools]\nexample = " + declaration + "\n",
                    stage=True,
                )
                self.policy(ok=False, message="checksum")

    def test_version_and_checksum_update_is_allowed(self) -> None:
        """Verify version and checksum update is allowed."""
        self.write(
            "mise/tools.toml",
            PIN.replace("1.2.3", "1.2.4").replace("ab" * 32, "cd" * 32),
            stage=True,
        )
        self.write("nix/home.nix", '{ description = "normal edit"; }\n', stage=True)
        self.policy()

    def test_tool_deletion_is_allowed(self) -> None:
        """Verify tool deletion is allowed."""
        self.write("mise/tools.toml", "[tools]\n", stage=True)
        self.policy()

    def test_move_preserves_checksum_requirement(self) -> None:
        """Verify move preserves checksum requirement."""
        self.git("mv", "mise/tools.toml", "mise/renamed.toml")
        self.write("mise/renamed.toml", '[tools]\nexample = "1.2.3"\n', stage=True)
        self.policy(ok=False, message="checksum")

    def test_extra_nix_file_is_rejected_without_reading_contents(self) -> None:
        """Verify extra nix file is rejected without reading contents."""
        (self.repo / "nix/extra.nix").write_bytes(b"\xff\x00")
        self.git("add", "--", "nix/extra.nix")
        self.policy(ok=False, message="allowlist")

    def test_nix_symlink_is_rejected(self) -> None:
        """Verify nix symlink is rejected."""
        path = self.repo / "nix/home.nix"
        path.unlink()
        path.symlink_to("/nonexistent/private")
        self.git("add", "--", "nix/home.nix")
        self.policy(ok=False, message="regular file")

    def test_whitelist_update_must_be_staged_with_new_module(self) -> None:
        """Verify whitelist update must be staged with new module."""
        self.write("bin/dotfiles", "FILES = {'home.nix', 'new.nix'}\n")
        self.write("nix/new.nix", "{}\n", stage=True)
        self.policy(ok=False, message="allowlist")
        self.git("add", "--", "bin/dotfiles")
        self.policy()

    def test_missing_whitelisted_file_is_rejected(self) -> None:
        """Verify missing whitelisted file is rejected."""
        self.git("rm", "--", "nix/home.nix")
        self.policy(ok=False, message="allowlist")

    def test_initial_commit_has_no_baseline(self) -> None:
        """Verify initial commit has no baseline."""
        self.git("update-ref", "-d", "HEAD")
        self.policy()


if __name__ == "__main__":
    unittest.main()
