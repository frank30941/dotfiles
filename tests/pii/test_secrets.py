# Copyright (c) 2026 frank30941
"""Run the pinned scanner offline on disposable Git repos with synthetic data."""

import base64
import runpy
import subprocess
import sys
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from hamcrest import assert_that, equal_to, is_in, not_

process_api = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fixture_process.py"),
)
run_process = process_api["run_process"]
check_output = process_api["check_output"]

ROOT = Path(__file__).resolve().parents[2]
SCANNER = runpy.run_path(str(ROOT / "lib/gitleaks.py"))
# Build a deliberately invalid fixture in memory. No usable credential is stored.
SAMPLE = b"gh" + b"p_" + b"aB1cD2eF3gH4iJ5kL6mN7oP8qR9sT0uV1wX2"
LEAK = b'example = "' + SAMPLE + b'"\n'
CLEAN = b"ordinary text\n"

# Rebuild a public Go checksum without embedding the scanner's false positive.
MODULE_LINE = (
    b"go.temporal.io/api v1.63.5 h1:"
    + base64.b64encode(
        bytes.fromhex(
            "735d7e90f6079175cbdd489284f75b303fb1b6fa86b1b4e26d403dca99a209ae",
        ),
    )
    + b"\n"
)


class SecretTests(unittest.TestCase):
    """Regression tests for secret."""

    @classmethod
    def setUpClass(cls) -> None:
        """Load the shared test dependencies once for this suite."""
        cls.tool = SCANNER["scanner"]()

    def setUp(self) -> None:
        """Prepare an isolated fixture for each test."""
        tmp = tempfile.TemporaryDirectory(prefix="scanner fixture ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.repo = self.home / "checkout"
        self.repo.mkdir()
        self.env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(self.home),
            "TMPDIR": str(self.home),
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_TEMPLATE_DIR": "",
            "GIT_AUTHOR_NAME": "Fixture",
            "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
            "GIT_COMMITTER_NAME": "Fixture",
            "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        }
        self.git("init", "-q")
        self.git("config", "core.hooksPath", "/dev/null")
        for name in (
            "lib/checked_process.py",
            "lib/git_commands.py",
            "lib/git_records.py",
            "lib/gitleaks.py",
            "bin/dotfiles",
            "bin/dotfiles-secrets",
            "config/mise/gitleaks/mise.toml",
        ):
            self.write(name, (ROOT / name).read_bytes())
        self.link = self.home / self.tool.relative_to(Path.home())
        self.link.parent.mkdir(parents=True)
        self.link.symlink_to(self.tool)

    def git(self, *args: str | Path) -> bytes:
        """Run Git and return its captured output."""
        return check_output(
            ["/usr/bin/git", *args],
            cwd=self.repo,
            env=self.env,
            stderr=subprocess.PIPE,
        )

    def write(self, name: str, data: bytes, *, stage: bool = False) -> None:
        """Write fixture content to the test repository."""
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        if stage:
            self.git("add", "--", name)

    def check(self, mode: str, status: int, **extra: str | Path) -> bytes:
        """Verify the command result against the expected outcome."""
        before = self.git("ls-files", "--stage", "-z")
        result = run_process(
            [sys.executable, "-IB", self.repo / "bin/dotfiles", "secrets", mode],
            check=False,
            cwd=self.repo,
            env=self.env | extra,
            capture_output=True,
        )
        output = result.stdout + result.stderr
        assert_that(SAMPLE, not_(is_in(output)))
        assert_that(b"private-example", not_(is_in(output)))
        assert_that(result.returncode, equal_to(status), str(output.decode()))
        assert_that(self.git("ls-files", "--stage", "-z"), equal_to(before))
        return output

    def test_scanner_initialization_error(self) -> None:
        """Incomplete modules and missing CLI entry points stay redacted."""
        for name in ("lib/gitleaks.py", "bin/dotfiles-secrets"):
            self.write(name, b"")
            output = self.check("staged", 2)
            assert_that(output, equal_to(b"ERROR: scanner unavailable\n"))

    def test_index_not_worktree_and_no_local_suppression(self) -> None:
        """Verify index not worktree and no local suppression."""
        self.check("staged", 0)
        self.write(
            "private-example.txt",
            LEAK.rstrip() + b" # gitleaks:allow\n",
            stage=True,
        )
        self.write("private-example.txt", CLEAN)
        assert_that(
            b"github-pat",
            is_in(self.check("staged", 1, GITLEAKS_CONFIG="/missing")),
        )
        self.check("current", 0)
        self.git("add", "--", "private-example.txt")
        self.write("private-example.txt", LEAK)
        self.check("staged", 0)
        self.check("current", 1)

    def test_alternate_index(self) -> None:
        """Verify alternate index."""
        self.write("alternate.txt", LEAK)
        index = str(self.home / "alternate index")
        run_process(
            ["/usr/bin/git", "add", "--", "alternate.txt"],
            cwd=self.repo,
            env=self.env | {"GIT_INDEX_FILE": index},
            check=True,
            capture_output=True,
        )
        self.check("staged", 1, GIT_INDEX_FILE=index)
        self.check("staged", 0)

    def check_history_exception(self, former: str, line: bytes) -> None:
        """Only history may accept the exact reviewed line at its former path."""
        self.write(former, line, stage=True)
        self.check("staged", 1)
        self.check("current", 1)
        self.git("commit", "-qm", "fixture base")
        assert_that(b"1 reviewed", is_in(self.check("history", 0)))
        self.write(former, b" " + line, stage=True)
        self.git("commit", "-qm", "fixture only")
        self.check("history", 1)

    def test_verified_checksum_only_in_history(self) -> None:
        """Require a matching regular file in every snapshot of this manifest."""
        digest = sha256(CLEAN).hexdigest().encode()
        entry = b'    "credentials.js": "' + digest + b'",\n'
        manifest = b"EXPECTED = {\n" + entry + b"}\n"
        self.write("checks.py", manifest, stage=True)
        self.write("src/credentials.js", CLEAN, stage=True)
        self.check("staged", 1)
        self.check("current", 1)
        self.git("commit", "-qm", "fixture base")
        assert_that(b"1 verified", is_in(self.check("history", 0)))
        self.write("src/credentials.js", b"changed\n", stage=True)
        self.git("commit", "-qm", "fixture only")
        self.check("history", 1)

    def test_history_uses_fixed_revisions(self) -> None:
        """Moving HEAD after selection must not change either pass of the scan."""
        digest = sha256(CLEAN).hexdigest().encode()
        self.write("credentials.js", CLEAN, stage=True)
        self.write(
            "checks.py",
            b'EXPECTED = {\n    "credentials.js": "' + digest + b'",\n}\n',
            stage=True,
        )
        self.git("commit", "-qm", "fixture base")
        api = runpy.run_path(str(self.repo / "bin/dotfiles-secrets"))
        records = api["records"]
        selected = records["history_revisions"]()
        self.write("credentials.js", LEAK, stage=True)
        self.git("commit", "-qm", "fixture only")
        resolve = Mock(return_value=selected)
        with patch.dict(records, history_revisions=resolve):
            result = api["run"]("history", self.tool, str(self.home))
        resolve.assert_called_once_with()
        assert_that(result, equal_to(0))
        self.check("history", 1)

    def test_checksum_lookalikes(self) -> None:
        """Block missing targets, unrelated keys and secrets beside real hashes."""
        digest = sha256(CLEAN).hexdigest().encode()
        self.write("credentials.js", CLEAN, stage=True)
        self.write(
            "checks.py",
            b'EXPECTED = {\n    "credentials.js": "' + digest + b'",\n'
            b'    "credentials.txt": "' + digest + b'",\n}\n'
            b'api_key = "' + digest + b'"\n' + LEAK,
            stage=True,
        )
        self.git("commit", "-qm", "fixture base")
        output = self.check("history", 1)
        assert_that(b"1 verified", is_in(output))
        assert_that(b"3 blocked", is_in(output))
        assert_that(digest, not_(is_in(output)))

    def test_unverified_manifest_context(self) -> None:
        """Reject ambiguous targets, strings and unrelated dictionary names."""
        digest = sha256(CLEAN).hexdigest().encode()
        entry = b'    "credentials.js": "' + digest + b'",\n'
        manifest = b"EXPECTED = {\n" + entry + b"}\n"
        self.write("credentials.js", CLEAN, stage=True)
        self.write("text.py", b'"""\n' + manifest + b'"""\n', stage=True)
        self.write("keys.py", b"KEYS = {\n" + entry + b"}\n", stage=True)
        self.git("commit", "-qm", "fixture base")
        assert_that(b"2 blocked", is_in(self.check("history", 1)))
        self.write("other/credentials.js", CLEAN, stage=True)
        self.write("checks.py", manifest, stage=True)
        self.git("commit", "-qm", "fixture only")
        assert_that(b"3 blocked", is_in(self.check("history", 1)))

    def test_symlink_is_not_checksum_evidence(self) -> None:
        """Even the exact digest of link text cannot verify a manifest entry."""
        target = "fixture.txt"
        digest = sha256(target.encode()).hexdigest().encode()
        (self.repo / "credentials.js").symlink_to(target)
        self.git("add", "--", "credentials.js")
        self.write(
            "checks.py",
            b'CHECKSUMS = {\n    "credentials.js": "' + digest + b'",\n}\n',
            stage=True,
        )
        self.git("commit", "-qm", "fixture base")
        assert_that(b"1 blocked", is_in(self.check("history", 1)))

    def test_removed_checksum_exception(self) -> None:
        """Verify the public module checksum against its reviewed line digest."""
        digest = "ebe7a14fde95d52ee32e6c9d6f8ba7f97b2937100893755767691967de366c01"
        line = MODULE_LINE.removesuffix(b"\n")
        assert_that(sha256(line).hexdigest(), equal_to(digest))
        self.check_history_exception("experiments/agent-queue/go.sum", MODULE_LINE)

    def test_removed_checksum_at_other_path(self) -> None:
        """Reject the same public checksum elsewhere in history."""
        self.write("other/go.sum", MODULE_LINE, stage=True)
        self.git("commit", "-qm", "fixture base")
        self.check("history", 1)

    def test_history_includes_deleted_and_other_refs(self) -> None:
        """Verify history includes deleted and other refs."""
        self.write("data", CLEAN, stage=True)
        self.git("commit", "-qm", "fixture base")
        self.write("data", LEAK, stage=True)
        self.git("commit", "-qm", "fixture only")
        self.git("rm", "-q", "--", "data")
        self.git("commit", "-qm", "fixture deletion")
        self.git("checkout", "-q", "-b", "clean", "HEAD~2")
        self.check("current", 0)
        self.check("history", 1)
        self.check("all", 1)

    def test_untracked_ignored_and_external_link(self) -> None:
        """Verify untracked ignored and external link."""
        self.write(".gitignore", b"ignored.txt\n")
        self.write("ignored.txt", LEAK)
        outside = self.home / "outside"
        outside.write_bytes(LEAK)
        (self.repo / "link").symlink_to(outside)
        self.check("current", 0)
        self.write("untracked.txt", LEAK)
        self.check("current", 1)

    def test_raw_link_target(self) -> None:
        """Read a dangling link verbatim without normalizing its path."""
        target = "./missing//file/"
        (self.repo / "link").symlink_to(target)
        current = runpy.run_path(str(self.repo / "lib/git_records.py"))["current"]
        entries = dict(current())
        assert_that(entries["link"], equal_to(target.encode()))

    def test_scanner_modes(self) -> None:
        """Lock down both argv variants independently of the shared builder."""
        detect = runpy.run_path(str(ROOT / "lib/pii/detect.py"))["detect"]
        prefix = [str(self.tool), "stdin"]
        config = ["--config", str(ROOT / "config/privacy/gitleaks-pii.toml")]
        flags = [
            "--no-banner",
            "--no-color",
            "--log-level=error",
            "--ignore-gitleaks-allow",
        ]
        depths = ["--max-decode-depth=5", "--max-archive-depth=3"]
        output = [
            "--redact=100",
            "--exit-code=42",
            "--report-format=json",
            "--report-path=-",
        ]
        tmp = str(self.home)
        for inspect, argv in (
            (detect, [*prefix, *config, *flags, *output]),
            (SCANNER["scan"], [*prefix, *flags, *depths, *output]),
        ):
            with patch("subprocess.run") as backend:
                backend.return_value = subprocess.CompletedProcess(argv, 0, b"[]", b"")
                inspect(self.tool, tmp, CLEAN)
                backend.assert_called_once_with(
                    argv,
                    check=False,
                    shell=False,
                    cwd=tmp,
                    env={"HOME": tmp, "TMPDIR": tmp, "PATH": "/usr/bin:/bin"},
                    input=CLEAN,
                    capture_output=True,
                    timeout=60,
                )

    def test_shared_scan_verifies_config_before_launch(self) -> None:
        """Even direct PII requests must use the intact configuration."""
        self.write("config/privacy/gitleaks-pii.toml", b'title = "fixture"\n')
        api = runpy.run_path(str(self.repo / "lib/gitleaks.py"))
        with patch("subprocess.run") as backend:
            with pytest.raises(ValueError, match=r"^$"):
                api["scan"](self.tool, str(self.home), CLEAN, pii=True)
            backend.assert_not_called()

    def test_replaced_scanner_is_rechecked(self) -> None:
        """Invalidate the binary digest when its inode changes between scans."""
        api = runpy.run_path(str(self.repo / "lib/checked_process.py"))
        with (
            patch.object(Path, "home", return_value=self.home),
            patch("subprocess.run") as backend,
        ):
            binary = api["scanner_path"]()
            replacement = self.home / "replacement"
            with replacement.open("wb") as stream:
                stream.truncate(binary.stat().st_size)
            assert_that(replacement.stat().st_size, equal_to(binary.stat().st_size))
            assert_that(binary, equal_to(self.link))
            replacement.replace(self.link)
            for pii in (False, True):
                with pytest.raises(ValueError, match=r"^$"):
                    api["scan"](api["scanner_command"](binary, pii=pii))
            backend.assert_not_called()

    def test_no_fallback_or_download(self) -> None:
        """Verify no fallback or download."""
        self.link.unlink()
        self.check("staged", 2)
        assert_that(bool(self.link.exists()), equal_to(obj=False))
        self.link.write_text("not the pinned binary")
        self.check("current", 2)
        self.check("invalid", 2)


if __name__ == "__main__":
    unittest.main()
