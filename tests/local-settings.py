# Copyright (c) 2026 frank30941
"""Offline tests for local defaults. Never run a server, a scheduled job or Nix."""

import json
import os
import runpy
import subprocess
import sys
import tempfile
import types
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from hamcrest import assert_that, equal_to, not_

run_process = runpy.run_path(
    str(Path(__file__).resolve().with_name("fixture_process.py")),
)["run_process"]

ROOT = Path(__file__).resolve().parents[1]


class LocalSettings(unittest.TestCase):
    """Regression tests for local settings."""

    def setUp(self) -> None:
        """Prepare an isolated fixture for each test."""
        tmp = tempfile.TemporaryDirectory(prefix="local settings ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.config = self.home / ".config/dotfiles"
        self.config.mkdir(mode=0o700, parents=True)
        env = patch.dict(
            os.environ,
            {"HOME": str(self.home), "PATH": "/usr/bin:/bin"},
            clear=True,
        )
        env.start()
        self.addCleanup(env.stop)

    def test_state_directory(self) -> None:
        """Verify state directory."""
        state = runpy.run_path(str(ROOT / "bin/dotfiles"))["state_directory"]
        assert_that(state(), equal_to(self.home / ".local/state/dotfiles"))
        os.environ["DOTFILES_STATE_DIR"] = str(self.home / "old state")
        assert_that(state(), equal_to(self.home / "old state"))
        assert_that(bool(state().exists()), equal_to(obj=False))
        for invalid in ("", "relative", "/some/../other"):
            os.environ["DOTFILES_STATE_DIR"] = invalid
            with pytest.raises(ValueError, match="DOTFILES_STATE_DIR"):
                state()

    def test_state_lock_and_record(self) -> None:
        """Verify state lock and record."""
        prepare = runpy.run_path(str(ROOT / "bin/dotfiles"))["prepare_state"]
        state = prepare()
        assert_that(state.stat().st_mode & 0o777, equal_to(0o700))
        state.chmod(0o777)
        with pytest.raises(RuntimeError):
            prepare()
        state.chmod(0o700)
        for name in ("lock", "last-switch.json"):
            link = state / name
            link.symlink_to(self.home / "unrelated")
            with pytest.raises(RuntimeError):
                prepare()
            link.unlink()

    def test_gitnexus_runtime(self) -> None:
        """Verify gitnexus runtime."""
        load = runpy.run_path(str(ROOT / "bin/gitnexus_local.py"))["load_runtime"]
        path = self.config.parent / "dotfiles-local-tools/gitnexus-runtime.json"
        path.parent.mkdir(mode=0o700)
        with pytest.raises(FileNotFoundError):
            load()
        good = {
            "storage": "isolated-test",
            "timezone": "UTC",
            "start_hour": 7,
            "end_hour": 13,
        }
        path.write_text(json.dumps(good))
        path.chmod(0o600)
        runtime = load()
        assert_that(runtime.storage, equal_to("isolated-test"))
        for day, hour, expected in [
            (1, 6, False),
            (1, 7, True),
            (1, 12, True),
            (1, 13, False),
            (6, 8, False),
        ]:
            assert_that(
                runtime.allows(datetime(2024, 1, day, hour, tzinfo=runtime.timezone)),
                equal_to(expected),
            )
        for invalid in [
            {"storage": ".."},
            {"storage": "/other"},
            {"start_hour": True},
            {"end_hour": 25},
            {"start_hour": 13},
        ]:
            path.write_text(json.dumps(good | invalid))
            with pytest.raises(ValueError, match="Invalid GitNexus"):
                load()
        path.write_text(json.dumps(good))
        path.chmod(0o644)
        with pytest.raises(ValueError, match="Unsafe GitNexus configuration file"):
            load()

    def test_gitnexus_entries_share_checkout_and_lock(self) -> None:
        """Verify gitnexus entries share checkout and lock."""
        directory = self.config.parent / "dotfiles-local-tools"
        directory.mkdir(mode=0o700)
        settings = {
            "gitnexus.json": {
                "alias": "fixture",
                "remote": "example.invalid",
                "hostnames": {"scheduled": "host-a", "update": "host-b"},
            },
            "gitnexus-runtime.json": {
                "storage": "isolated",
                "timezone": "UTC",
                "start_hour": 1,
                "end_hour": 3,
            },
        }
        for name, data in settings.items():
            path = directory / name
            path.write_text(json.dumps(data))
            path.chmod(0o600)
        module = types.ModuleType("gitnexus_local")
        module.__dict__.update(runpy.run_path(str(ROOT / "bin/gitnexus_local.py")))
        with (
            patch.dict(sys.modules, gitnexus_local=module),
            patch("subprocess.Popen", side_effect=AssertionError),
        ):
            for entry, host in settings["gitnexus.json"]["hostnames"].items():
                # Import declarations only. Never invoke main or access a real checkout.
                config = runpy.run_path(str(ROOT / f"bin/gitnexus-main-{entry}.py"))
                assert_that(
                    config["WORK"],
                    equal_to(self.home / ".local/share/isolated/fixture"),
                )
                assert_that(
                    config["STATE"],
                    equal_to(self.home / ".local/state/isolated"),
                )
                assert_that(config["EXPECTED_HOST"], equal_to(host))

    def test_cortex_uses_only_selected_stub(self) -> None:
        """Verify cortex uses only selected stub."""

        def launch(**extra: str | Path) -> subprocess.CompletedProcess:
            return run_process(
                ["/bin/zsh", "-f", ROOT / "bin/cortex-mcp"],
                check=False,
                env=dict(os.environ, **extra),
                capture_output=True,
                text=True,
            )

        assert_that(launch().returncode, not_(equal_to(0)))
        path = self.config / "cortex-mcp-server.path"
        for name in ("local stub", "env stub"):
            server = self.home / name
            python = server / ".venv/bin/python"
            python.parent.mkdir(parents=True)
            python.write_text(
                '#!/bin/sh\necho "${PWD##*/} $MCP_TRANSPORT '
                '$MCP_WRITE_TOOLS_ENABLED $MCP_ISOLATE_ENDPOINT_TOOL_ENABLED"\n',
            )
            python.chmod(0o700)
            (server / "src").mkdir()
            (server / "src/main.py").touch()
            (server / ".env").touch()
        path.write_text(str(self.home / "local stub") + "\n")
        path.chmod(0o600)
        assert_that(launch().stdout, equal_to("local stub stdio false false\n"))
        assert_that(
            launch(CORTEX_MCP_SERVER_DIR=str(server)).stdout,
            equal_to("env stub stdio false false\n"),
        )
        assert_that(
            launch(CORTEX_MCP_SERVER_DIR="relative").returncode,
            not_(equal_to(0)),
        )
        path.chmod(0o644)
        assert_that(launch().returncode, not_(equal_to(0)))
        path.chmod(0o600)
        self.config.chmod(0o755)
        assert_that(launch().returncode, not_(equal_to(0)))
        self.config.chmod(0o700)
        path.write_text(str(server) + "\nother")
        assert_that(launch().returncode, not_(equal_to(0)))

    def test_aliases(self) -> None:
        """Verify aliases."""
        (self.config / "obsidian-vault.path").write_text("/sample vault\n")
        (self.config / "android-avd").write_text("test-device\n")
        for name in ("obsidian-vault.path", "android-avd"):
            (self.config / name).chmod(0o600)
        emulator = self.home / "test sdk/emulator/emulator"
        emulator.parent.mkdir(parents=True)
        emulator.write_text('#!/bin/sh\necho "$# $*"\n')
        emulator.chmod(0o700)
        script = """set -eu
open() { shift 2; print -r -- "$# $*"; }
source "$1"
eval 'cbp --reuse-window'
ANDROID_HOME="$HOME/test sdk"
eval 'laphone -no-audio'
ANDROID_AVD=override
eval laphone
"""
        result = run_process(
            ["/bin/zsh", "-fc", script, "test", ROOT / "nix/modules/zsh/aliases.zsh"],
            check=False,
            capture_output=True,
            text=True,
        )
        assert_that(result.returncode, equal_to(0), str(result.stderr))
        (self.config / "obsidian-vault.path").chmod(0o644)
        rejected = run_process(
            ["/bin/zsh", "-fc", script, "test", ROOT / "nix/modules/zsh/aliases.zsh"],
            check=False,
            capture_output=True,
            text=True,
        )
        assert_that(rejected.returncode, not_(equal_to(0)))
        assert_that(rejected.stdout, equal_to(""))
        assert_that(
            result.stdout.splitlines(),
            equal_to(
                [
                    "2 /sample vault/boilerplates --reuse-window",
                    "3 -avd test-device -no-audio",
                    "2 -avd override",
                ],
            ),
        )


if __name__ == "__main__":
    unittest.main()
