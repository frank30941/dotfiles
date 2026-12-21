# Copyright (c) 2026 frank30941
"""Offline boundary tests; never run installers, real activation, or private hooks."""

import importlib.machinery
import importlib.util
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from hamcrest import assert_that, equal_to, is_in, not_

run_process = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fixture_process.py"),
)["run_process"]

ROOT = Path(__file__).resolve().parents[2]
loader = importlib.machinery.SourceFileLoader(
    "dotfiles_manager",
    str(ROOT / "lib/darwin.py"),
)
spec = importlib.util.spec_from_loader(loader.name, loader)
manager = importlib.util.module_from_spec(spec)
loader.exec_module(manager)


class SourceBoundaryTests(unittest.TestCase):
    """Regression tests for source boundary."""

    def setUp(self) -> None:
        """Prepare an isolated fixture for each test."""
        self.tmp = tempfile.TemporaryDirectory(prefix="dotfiles-source-test-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        shutil.copytree(ROOT / "nix", self.root / "nix")
        (self.root / "bin").mkdir()
        (self.root / "lib").mkdir()
        for name in ("darwin.py", "local_account.py"):
            shutil.copy2(ROOT / "lib" / name, self.root / "lib")
        shutil.copy2(ROOT / "lib/git_commands.py", self.root / "lib")
        shutil.copy2(ROOT / "lib/checked_process.py", self.root / "lib")
        shutil.copy2(ROOT / "bin/dotfiles", self.root / "bin/dotfiles")
        (self.root / ".gitignore").write_text("nix/ignored-extra\n")
        self.env = {
            "HOME": str(self.root),
            "PATH": "/usr/bin:/bin",
            "TMPDIR": tempfile.gettempdir(),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
        }
        for args in (
            ["init", "-q"],
            [
                "add",
                "--",
                "nix",
                "bin/dotfiles",
                "lib/darwin.py",
                "lib/local_account.py",
                "lib/checked_process.py",
                "lib/git_commands.py",
                ".gitignore",
            ],
            [
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.invalid",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-qm",
                "fixture",
            ],
        ):
            run_process(
                ["/usr/bin/git", *args],
                cwd=self.root,
                env=self.env,
                check=True,
                capture_output=True,
            )

    def preflight(self) -> subprocess.CompletedProcess:
        """Run preflight against the temporary checkout."""
        result = run_process(
            [sys.executable, "-B", str(self.root / "bin/dotfiles"), "preflight"],
            check=False,
            cwd=self.root,
            env=self.env,
            capture_output=True,
            text=True,
        )
        assert_that(
            bool((self.root / ".local").exists()),
            equal_to(obj=False),
            "preflight must not create activation state",
        )
        return result

    def test_preflight_accepts_reviewed_clean_source_without_building(self) -> None:
        """Verify preflight accepts reviewed clean source without building."""
        result = self.preflight()
        assert_that(result.returncode, equal_to(0), str(result.stderr))

    def test_preflight_rejects_uncommitted_source(self) -> None:
        """Verify preflight rejects uncommitted source."""
        with (self.root / "nix/flake.nix").open("a") as f:
            f.write("\n# unreviewed change\n")
        result = self.preflight()
        assert_that(result.returncode, not_(equal_to(0)))
        assert_that("working tree is not clean", is_in(result.stderr))

    def test_preflight_rejects_ignored_extra_input(self) -> None:
        """Verify preflight rejects ignored extra input."""
        (self.root / "nix/ignored-extra").write_text("unreviewed fixture")
        result = self.preflight()
        assert_that(result.returncode, not_(equal_to(0)))
        assert_that("file list changed", is_in(result.stderr))

    def test_preflight_rejects_source_symlink(self) -> None:
        """Verify preflight rejects source symlink."""
        target = self.root / "nix/flake.nix"
        target.unlink()
        target.symlink_to(ROOT / "nix/flake.nix")
        result = self.preflight()
        assert_that(result.returncode, not_(equal_to(0)))
        assert_that("Symlink", is_in(result.stderr))

    def test_account_requires_matching_home_and_non_root_uid(self) -> None:
        """Verify account requires matching home and non root uid."""
        user = SimpleNamespace(pw_name="fixture", pw_dir=str(self.root))
        with (
            patch.dict(os.environ, self.env, clear=True),
            patch("pwd.getpwuid", return_value=user),
        ):
            with patch("os.getuid", return_value=0), pytest.raises(RuntimeError):
                manager.local_account()
            with patch("os.getuid", return_value=501):
                assert_that(manager.local_account()["username"], equal_to("fixture"))
                user.pw_dir = str(self.root / "other")
                with pytest.raises(RuntimeError):
                    manager.local_account()

    def test_account_requires_traversable_absolute_home(self) -> None:
        """Do not accept paths that only normalize to the account directory."""
        user = SimpleNamespace(pw_name="fixture", pw_dir=str(self.root))
        with (
            patch.dict(os.environ, self.env, clear=True),
            patch("pwd.getpwuid", return_value=user),
            patch("os.getuid", return_value=501),
            chdir(self.root),
        ):
            del os.environ["HOME"]
            with pytest.raises(RuntimeError):
                manager.local_account()
            os.environ["HOME"] = str(self.root / "bin" / "..")
            assert_that(manager.local_account()["homeDirectory"], equal_to(user.pw_dir))
            for value in (
                ".",
                self.root / "missing" / "..",
                self.root / ".gitignore" / "..",
            ):
                os.environ["HOME"] = str(value)
                with self.subTest(value=value), pytest.raises(RuntimeError):
                    manager.local_account()

    def test_unreviewed_account_file_rejected_before_evaluation(self) -> None:
        """Verify unreviewed account file rejected before evaluation."""
        (self.root / "nix/account.json").write_text("{}")
        with (
            patch.object(manager, "ROOT", self.root),
            pytest.raises(RuntimeError, match="file list"),
            manager.nix_source(),
        ):
            self.fail("unreviewed source accepted")

    def test_nix_commands_reject_dirty_source(self) -> None:
        """Verify nix commands reject dirty source."""
        (self.root / "unreviewed").touch()
        with (
            patch.dict(os.environ, self.env, clear=True),
            patch("os.getuid", return_value=0),
        ):
            main = runpy.run_path(str(self.root / "bin/dotfiles"))["main"]
            for mode in manager.NIX_COMMANDS:
                with (
                    self.subTest(mode=mode),
                    patch.object(sys, "argv", ["dotfiles", mode]),
                    pytest.raises(RuntimeError, match="not clean"),
                ):
                    main()

    def test_nix_commands_preserve_lock_and_stage_only_reviewed_inputs(self) -> None:
        # Stop at the Nix process boundary: no daemon access or actual build.
        """Verify nix commands preserve lock and stage only reviewed inputs."""
        user = SimpleNamespace(pw_name="fixture", pw_dir=str(self.root))
        with (
            patch.object(manager, "ROOT", self.root),
            patch.dict(os.environ, self.env, clear=True),
            patch("pwd.getpwuid", return_value=user),
            patch("os.getuid", return_value=501),
        ):
            original = manager.check_output

            def stop_at_nix(args: list[str], **kwargs: object) -> object:
                if args[0] == manager.NIX:
                    assert_that("--no-update-lock-file", is_in(args))
                    assert_that("--no-write-lock-file", is_in(args))
                    assert_that("--impure", not_(is_in(args)))
                    assert_that("--offline" in args, equal_to(obj=False))
                    assert_that(
                        "--dry-run" in args,
                        equal_to(mode.endswith("-preview")),
                    )
                    assert_that(
                        args[1],
                        equal_to("eval" if mode == "darwin-brewfile" else "build"),
                    )
                    if args[1] == "build":
                        assert_that("--no-link", is_in(args))
                    path, attr = args[-1].removeprefix("path:").split("#")
                    assert_that(attr, equal_to(expected))
                    source = Path(path)
                    assert_that(
                        {
                            str(p.relative_to(source))
                            for p in source.rglob("*")
                            if p.is_file()
                        },
                        equal_to(manager.FILES | {"account.json"}),
                    )
                    assert_that(
                        json.loads((source / "account.json").read_text()),
                        equal_to(
                            {"username": "fixture", "homeDirectory": str(self.root)},
                        ),
                    )
                    assert_that(
                        (source / "flake.lock").read_bytes(),
                        equal_to((self.root / "nix/flake.lock").read_bytes()),
                    )
                    msg = "stopped before Nix"
                    raise RuntimeError(msg)
                return original(args, **kwargs)

            with patch.object(
                manager,
                "check_output",
                side_effect=stop_at_nix,
            ):
                for mode, expected in {
                    "darwin-preview": "darwinConfigurations.local.system",
                    "darwin-build": "darwinConfigurations.local.system",
                    "darwin-brewfile": (
                        "darwinConfigurations.local.config.homebrew.brewfile"
                    ),
                }.items():
                    with (
                        self.subTest(mode=mode, target=expected),
                        pytest.raises(RuntimeError, match="stopped before Nix"),
                    ):
                        manager.nix_output(mode)


@pytest.mark.parametrize(
    "command",
    ["build", "home-preview", "home-build", "check", "activate", "rollback"],
)
def test_reject_standalone_commands(command: str, tmp_path: Path) -> None:
    """Reject retired commands even on a minimal checkout without Darwin."""
    cli = tmp_path / "bin/dotfiles"
    cli.parent.mkdir()
    shutil.copyfile(ROOT / "bin/dotfiles", cli)
    with (
        patch.object(sys, "argv", ["dotfiles", command]),
        pytest.raises(SystemExit, match="Usage: dotfiles"),
    ):
        runpy.run_path(str(cli))["main"]()


class ShellBoundaryTests(unittest.TestCase):
    """Regression tests for shell boundary."""

    def test_vault_aliases_quote_home_and_override(self) -> None:
        """Verify vault aliases quote home and override."""
        result = run_process(
            [
                "/bin/zsh",
                "-fc",
                """source "$1"
open() { shift 2; print -l -- "$#:$1"; }
OBSIDIAN_VAULT="/example home/vault"
eval cbp
OBSIDIAN_VAULT="/custom vault"
eval cpr
""",
                "test",
                str(ROOT / "shell/aliases.zsh"),
            ],
            env={"HOME": "/example home", "PATH": "/usr/bin:/bin"},
            capture_output=True,
            text=True,
            check=True,
        )
        assert_that(
            result.stdout.splitlines(),
            equal_to(
                ["1:/example home/vault/boilerplates", "1:/custom vault/projects"],
            ),
        )

    def test_shadow_mise_is_not_executed(self) -> None:
        """Verify shadow mise is not executed."""
        with tempfile.TemporaryDirectory(prefix="dotfiles-shadow-test-") as directory:
            root = Path(directory)
            fake = root / "mise"
            fake.write_text(
                '#!/bin/sh\nprintf "SHADOW_EXECUTED\\n" '
                '>&2\nprintf "print SHADOW_EVAL\\n"\n',
            )
            fake.chmod(0o755)
            result = run_process(
                [
                    "/bin/zsh",
                    "-fic",
                    'source "$1"',
                    "test",
                    str(ROOT / "shell/mise-interactive.zsh"),
                ],
                check=False,
                env={"HOME": directory, "PATH": directory + ":/usr/bin:/bin"},
                capture_output=True,
                text=True,
            )
            assert_that("SHADOW_EXECUTED", not_(is_in(result.stderr)))
            assert_that("SHADOW_EVAL", not_(is_in(result.stdout)))
            assert_that(result.returncode, not_(equal_to(0)))

    def test_bazel_alias_requires_explicit_version_and_preserves_arguments(
        self,
    ) -> None:
        """Verify bazel alias requires explicit version and preserves arguments."""
        with tempfile.TemporaryDirectory(prefix="dotfiles-bazel-test-") as directory:
            fake = Path(directory) / "bazelisk"
            fake.write_text(
                '#!/bin/sh\nprintf "%s\\n" "$USE_BAZEL_FALLBACK_VERSION" '
                '"$USE_BAZEL_VERSION" "$@"\n',
            )
            fake.chmod(0o755)
            result = run_process(
                [
                    "/bin/zsh",
                    "-fc",
                    'source "$1"\neval \'bazel query "two words"\'',
                    "test",
                    str(ROOT / "shell/aliases.zsh"),
                ],
                check=False,
                env={
                    "HOME": directory,
                    "PATH": directory + ":/usr/bin:/bin",
                    "USE_BAZEL_VERSION": "9.3.2",
                },
                capture_output=True,
                text=True,
            )
            assert_that(result.returncode, equal_to(0), str(result.stderr))
            assert_that(
                result.stdout.splitlines(),
                equal_to(["error:", "9.3.2", "query", "two words"]),
            )


if __name__ == "__main__":
    unittest.main()
