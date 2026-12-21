# Copyright (c) 2026 frank30941
"""Offline tests with disposable indexes and synthetic identities only."""

import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pytest
from hamcrest import assert_that, equal_to, is_in, not_

process_api = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fixture_process.py"),
)
run_process = process_api["run_process"]
check_output = process_api["check_output"]

ROOT = Path(__file__).resolve().parents[2]
CHECK = ROOT / "bin/check-public-commit"
EMAIL = "12345+sample-user@users.noreply.github.com"


def test_public_commit_initialization_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A broken process module must not expose the checkout or traceback."""
    command = tmp_path / "bin/check-public-commit"
    command.parent.mkdir()
    shutil.copyfile(CHECK, command)
    helper = tmp_path / "lib/checked_process.py"
    helper.parent.mkdir()
    helper.write_text('raise RuntimeError("private-value")')
    with pytest.raises(SystemExit) as error:
        runpy.run_path(str(command), run_name="__main__")
    assert_that(error.value.code, equal_to(1))
    output = capsys.readouterr().err
    assert_that("FAIL: cannot verify public Git identity", is_in(output))
    for value in ("private-value", "Traceback", str(tmp_path)):
        assert_that(value, not_(is_in(output)))


class PublicCommitTests(unittest.TestCase):
    """Regression tests for public commit."""

    def setUp(self) -> None:
        """Prepare an isolated fixture for each test."""
        tmp = tempfile.TemporaryDirectory(prefix="public commit ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.repo = self.home / "checkout"
        self.env = {
            "HOME": str(self.home),
            "PATH": "/usr/bin:/bin",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "GIT_TEMPLATE_DIR": "",
            "GIT_OPTIONAL_LOCKS": "0",
            "TMPDIR": str(self.home),
        }
        self.repo.mkdir()
        self.git("init", "-q")
        shutil.copyfile(ROOT / ".gitignore", self.repo / ".gitignore")
        (self.repo / "config/git").mkdir(parents=True)
        for name in ("public", "personal", "work", "ssh-github"):
            file = f"config/git/{name}.conf"
            shutil.copyfile(ROOT / file, self.repo / file)
            self.git("add", "--", file)
        self.profile = self.home / ".config/dotfiles/git-public.conf"
        self.profile.parent.mkdir(parents=True, mode=0o700)
        self.write_profile(EMAIL)
        self.git(
            "config",
            "--local",
            "--add",
            "include.path",
            str(self.repo / "config/git/public.conf"),
        )

    def write_profile(self, email: str) -> None:
        """Write a public identity profile for the fixture."""
        self.profile.write_text(f"[user]\nname = Sample User\nemail = {email}\n")
        self.profile.chmod(0o600)

    def git(self, *args: str | Path, **overrides: str | Path) -> bytes:
        """Run Git and return its captured output."""
        return check_output(
            ["/usr/bin/git", *args],
            cwd=self.repo,
            env=self.env | overrides,
            stderr=subprocess.PIPE,
        )

    def check(self, *, ok: bool, **overrides: str | Path) -> None:
        """Verify the command result against the expected outcome."""
        before = self.git("ls-files", "--stage", "-z", **overrides)
        result = run_process(
            [sys.executable, "-IB", CHECK],
            check=False,
            cwd=self.repo,
            env=self.env | overrides,
            capture_output=True,
            text=True,
        )
        assert_that(
            result.returncode,
            equal_to(0 if ok else 1),
            str(result.stdout + result.stderr),
        )
        assert_that("PASS:" if ok else "FAIL:", is_in(result.stdout + result.stderr))
        for value in (
            "Sample User",
            "private-value",
            "example.invalid",
            "noreply.github.com",
            str(self.home),
        ):
            assert_that(value, not_(is_in(result.stdout + result.stderr)))
        assert_that(
            before,
            equal_to(self.git("ls-files", "--stage", "-z", **overrides)),
        )

    def test_public_profile_and_examples(self) -> None:
        """Verify public profile and examples."""
        for name in (
            ".env.example",
            "docs/.env.example",
            "docs/key.md",
            "bin/credentials.mjs",
        ):
            path = self.repo / name
            path.parent.mkdir(exist_ok=True)
            path.touch()
            self.git("add", "--", name)
        (self.repo / "git-personal.conf").touch()
        self.check(ok=True)
        self.write_profile("sample-user@users.noreply.github.com")
        self.check(ok=True)

    def test_wrong_author_or_committer_even_with_another_noreply(self) -> None:
        """Verify wrong author or committer even with another noreply."""
        for role in ("AUTHOR", "COMMITTER"):
            for field, value in [
                ("NAME", "private-value"),
                ("EMAIL", "private-value@example.invalid"),
                ("EMAIL", "234+other@users.noreply.github.com"),
            ]:
                with self.subTest(role=role, field=field, value=value):
                    self.check(ok=False, **{f"GIT_{role}_{field}": value})
        self.check(
            ok=False,
            GIT_CONFIG_COUNT="1",
            GIT_CONFIG_KEY_0="user.email",
            GIT_CONFIG_VALUE_0="private-value@example.invalid",
        )

    def test_requires_local_profile_and_valid_noreply(self) -> None:
        """Verify requires local profile and valid noreply."""
        for email in (
            "private-value@example.invalid",
            EMAIL + ".invalid",
            f"123+@{EMAIL.partition('@')[2]}",
        ):
            self.write_profile(email)
            self.check(ok=False)
        self.write_profile(EMAIL)
        self.profile.chmod(0o644)
        self.check(ok=False)
        self.profile.chmod(0o600)
        self.profile.parent.chmod(0o755)
        self.check(ok=False)
        self.profile.parent.chmod(0o700)
        self.profile.unlink()
        self.check(ok=False)
        self.write_profile(EMAIL)
        self.git("config", "--local", "--unset-all", "include.path")
        self.git("config", "--local", "user.name", "Sample User")
        self.git("config", "--local", "user.email", EMAIL)
        self.check(ok=False)

    def test_profile_symlink_is_rejected(self) -> None:
        """Verify profile symlink is rejected."""
        target = self.home / "private-value"
        self.profile.rename(target)
        self.profile.symlink_to(target)
        self.check(ok=False)

    def test_ignored_and_force_added_paths(self) -> None:
        """Verify ignored and force added paths."""
        for name in (
            "git-personal.conf",
            "git-public.conf",
            "git-work.conf",
            "ssh-git.conf",
            "gitnexus.json",
            "gitnexus-runtime.json",
            "openviking.json",
            "android-avd",
            "obsidian-vault.path",
            "cortex-mcp-server.path",
            "local.env",
            ".env",
            ".env.production",
            "secrets.zsh",
            "monorepo-test-env.zsh",
            "key.pem",
            "test.key",
            "test.p12",
            "test.pfx",
            "private-backup/data",
            ".config/dotfiles/extra",
            ".config/dotfiles-local-tools/extra",
            "git/public.conf",
            "git/other.conf",
            "config/git/other.conf",
        ):
            with self.subTest(name=name):
                rel = (
                    name
                    if name.startswith(("git/", "config/git/"))
                    else "private-value/" + name
                )
                path = self.repo / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
                self.git("check-ignore", "--", rel)
                self.git("add", "-f", "--", rel)
                path.unlink()  # The proposed index still contains it.
                self.check(ok=False)
                self.git("update-index", "--force-remove", "--", rel)
        self.check(ok=True)

    def test_alternate_index_and_symlink(self) -> None:
        """Verify alternate index and symlink."""
        name = "private-value\ncopy/GIT-PUBLIC.CONF"
        path = self.repo / name
        path.parent.mkdir()
        path.symlink_to("missing")
        index = str(self.home / "alternate-index")
        self.git("add", "-f", "--", name, GIT_INDEX_FILE=index)
        self.check(ok=False, GIT_INDEX_FILE=index)
        self.check(ok=True)


if __name__ == "__main__":
    unittest.main()
