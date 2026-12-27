# Copyright (c) 2026 frank30941
"""Doctor fixtures never invoke installed tools or private startup files."""

import json
import os
import plistlib
import runpy
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from hamcrest import assert_that, equal_to, is_in, not_

run_process = runpy.run_path(
    str(Path(__file__).resolve().with_name("fixture_process.py")),
)["run_process"]

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT), *sys.path]):
    from lib.doctor import diagnose


class DoctorTests(unittest.TestCase):
    """Regression tests for doctor."""

    def setUp(self) -> None:
        """Prepare an isolated fixture for each test."""
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name).resolve()
        self.root = self.home / ".dotfiles"
        (self.root / "bin").mkdir(parents=True)
        (self.root / "config/mise").mkdir(parents=True)
        for name in (
            "lib/pii/policy.py",
            "lib/pii/detect.py",
            "config/privacy/gitleaks-pii.toml",
            "config/privacy/policy.toml",
            ".pre-commit-config.yaml",
            "config/mise/gitleaks/mise.toml",
            "config/uv/pyinstaller.toml",
            "nix/flake.nix",
            "nix/flake.lock",
            "nix/homebrew-manifest.nix",
            "nix/hosts/darwin.nix",
            "nix/modules/darwin/homebrew.nix",
            "nix/modules/darwin/disk-watch.nix",
            "nix/modules/darwin/disk-watch.pl",
            "shell/zshenv",
            "shell/zprofile",
        ):
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, self.root / name)
        shutil.copy(ROOT / "bin/pre-push", self.root / "bin/pre-push")
        for name in ("zshenv", "zprofile"):
            (self.home / f".{name}").write_text(
                f'source "$HOME/.dotfiles/shell/{name}"\n',
            )
        for name in (
            "shell_loaders.py",
            "checked_process.py",
            "git_records.py",
            "gitleaks.py",
            "git_commands.py",
            "tool_commands.py",
            "dotfiles",
            "tool_versions.py",
            "uv_tools.py",
            "mise_paths.py",
            "__init__.py",
            "dotfiles-pii",
            "dotfiles-secrets",
            "check-public-commit",
            "check-supply-chain",
            "pii/push.py",
            "public_skills.py",
            "public_identity.py",
            "darwin.py",
        ):
            folder = "lib" if name.endswith(".py") else "bin"
            shutil.copyfile(ROOT / folder / name, self.root / folder / name)
        shutil.copytree(
            ROOT / "lib/doctor",
            self.root / "lib/doctor",
            ignore=shutil.ignore_patterns("__pycache__"),
        )
        self.config = self.root / "config/mise/config.toml"
        self.config.write_text('[tools]\nnode="24.24.0"\n"npm:openwiki"="0.5.2"\n')
        self.data = self.home / ".local/share/mise"
        self.node = self.data / "installs/node/24.24.0/bin/node"
        self.shim = self.data / "shims/openwiki"
        self.wrapper = self.root / "bin/mise-cli/openwiki"
        node_entries = [
            directory / name
            for directory in (self.shim.parent, self.wrapper.parent)
            for name in ("node", "npm", "npx")
        ]
        for file in (self.node, self.shim, self.wrapper, *node_entries):
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text("#!/bin/sh\nexit 99\n")
            file.chmod(0o700)
        meta = (
            self.data / "installs/npm-openwiki/0.5.2/node_modules/openwiki/package.json"
        )
        meta.parent.mkdir(parents=True)
        meta.write_text(json.dumps({"name": "openwiki", "version": "0.5.2"}))
        self.env = {
            "HOME": str(self.home),
            "PATH": f"{self.wrapper.parent}:{self.shim.parent}",
        }

    def run_doctor(self) -> tuple[int, str]:
        """Return the status and captured diagnostic messages."""
        lines = []
        with (
            patch.object(sys, "platform", "linux"),
            patch(
                "subprocess.Popen",
                side_effect=AssertionError("must not execute tools"),
            ),
        ):
            status = diagnose(
                self.root,
                self.home,
                self.env,
                lines.append,
                lines.append,
            )
        return status, "\n".join(lines)

    def _run_without_reading(self, forbidden: Path) -> tuple[int, str]:
        target = forbidden.resolve()
        original = Path.read_text

        def guarded(path: Path, *args: object, **kwargs: object) -> object:
            if path.resolve() == target:
                self.fail("unexpected read of untrusted package metadata")
            return original(path, *args, **kwargs)

        with patch.object(Path, "read_text", guarded):
            return self.run_doctor()

    def test_pyinstaller_declaration_required_even_before_install(self) -> None:
        """An absent tool is optional, but a broken checkout must fail."""
        status, text = self.run_doctor()
        assert_that(status, equal_to(0))
        assert_that("WARN uv PyInstaller:", is_in(text))
        (self.root / "config/uv/pyinstaller.toml").unlink()
        status, text = self.run_doctor()
        assert_that(status, equal_to(1))
        assert_that("FAIL uv PyInstaller declaration:", is_in(text))
        assert_that("Summary:", is_in(text))

    def test_pii_default_hooks_and_binary(self) -> None:
        """Verify pii default hooks and binary."""
        hooks = self.root / ".git/hooks"
        hooks.mkdir(parents=True)
        (hooks / "pre-push").symlink_to("../../bin/pre-push")
        (hooks / "commit-msg").write_text("never run or display this")
        (hooks / "commit-msg").chmod(0o700)
        status, text = self.run_doctor()
        assert_that(status, equal_to(0), str(text))
        for check in (
            "PASS PII policy",
            "PASS PII detector",
            "PASS PII hook declarations",
            "WARN PII Gitleaks",
            "WARN PII default pre-commit",
            "PASS PII default pre-push",
            "UNKNOWN PII default commit-msg",
            "UNKNOWN PII hooks",
        ):
            assert_that(check + ":", is_in(text))
        assert_that("never run or display this", not_(is_in(text)))
        pin = tomllib.loads((self.root / "config/mise/gitleaks/mise.toml").read_text())
        version = pin["tools"]["github:gitleaks/gitleaks"]["version"]
        binary = (
            self.home
            / ".local/share/dotfiles/mise-gitleaks/installs"
            / "github-gitleaks-gitleaks"
            / version
            / "gitleaks"
        )
        binary.parent.mkdir(parents=True)
        binary.write_bytes(b"fixture")
        binary.chmod(0o700)
        digest = sha256(b"fixture").hexdigest()
        source = self.root / "lib/checked_process.py"
        original = runpy.run_path(str(source))["BINARY_SHA256"]
        source.write_text(source.read_text().replace(original, digest))
        status, text = self.run_doctor()
        assert_that(status, equal_to(0), str(text))
        assert_that("PASS PII Gitleaks:", is_in(text))
        binary.write_bytes(b"corrupt")
        (hooks / "commit-msg").chmod(0o600)
        status, text = self.run_doctor()
        assert_that(status, equal_to(1))
        assert_that("FAIL PII Gitleaks:", is_in(text))
        assert_that("FAIL PII default commit-msg:", is_in(text))

    def test_missing_identity_rules(self) -> None:
        """Both public commit and PII require the shared identity module."""
        path = self.root / "lib/public_identity.py"
        path.unlink()
        for state in ("missing", "empty", "blank", "link"):
            if state == "empty":
                path.touch()
            elif state == "blank":
                path.write_bytes(b" \t\n")
            if state == "link":
                path.unlink()
                path.symlink_to(ROOT / "lib/public_identity.py")
            status, text = self.run_doctor()
            assert_that(status, equal_to(1), state)
            assert_that("FAIL PII hook declarations:", is_in(text), state)

    def test_pii_broken_declarations(self) -> None:
        """Verify pii broken declarations."""
        (self.root / "config/privacy/policy.toml").write_text("version = 1")
        (self.root / "config/privacy/gitleaks-pii.toml").write_text("corrupt")
        (self.root / ".git").write_text("gitdir: private-value")
        for name, token in [
            (".pre-commit-config.yaml", "pii staged --private-if-present"),
            (".pre-commit-config.yaml", "pii message --private-if-present"),
            (".pre-commit-config.yaml", "bin/check-supply-chain"),
            ("bin/pre-push", "pii push --private-if-present"),
        ]:
            path = self.root / name
            source = path.read_text()
            path.write_text(source.replace(token, token.rpartition(" ")[0]))
            status, text = self.run_doctor()
            assert_that(status, equal_to(1))
            assert_that("FAIL PII policy:", is_in(text))
            assert_that("FAIL PII detector:", is_in(text))
            assert_that("FAIL PII hook declarations:", is_in(text))
            assert_that("UNKNOWN PII hooks:", is_in(text))
            assert_that("private-value", not_(is_in(text)))
            path.write_text(source)

    def test_hook_overrides_cannot_mask_a_disabled_check(self) -> None:
        """A matching command must be the active declaration, not a decoy."""
        config = self.root / ".pre-commit-config.yaml"
        source = config.read_text()
        for hook, extra in (
            ("pii-staged", "entry: private-value"),
            ("pii-message", "pass_filenames: no"),
            ("supply-chain-policy", "always_run: false"),
            ("pii-message", "args: [private-value]"),
        ):
            with self.subTest(hook=hook, extra=extra):
                marker = f"- id: {hook}\n"
                config.write_text(source.replace(marker, marker + f"        {extra}\n"))
                status, text = self.run_doctor()
                assert_that(status, equal_to(1))
                assert_that("FAIL PII hook declarations:", is_in(text))
                assert_that("private-value", not_(is_in(text)))

    def test_push_must_propagate_scan_failure(self) -> None:
        """Reject unreachable checks and swallowed failures without executing hooks."""
        push = self.root / "bin/pre-push"
        source = push.read_text()
        for flags in ("set -u", "exit 0", "set -eu\nif false; then"):
            with self.subTest(flags=flags):
                push.write_text(source.replace("set -eu", flags))
                status, text = self.run_doctor()
                assert_that(status, equal_to(1))
                assert_that("FAIL PII hook declarations:", is_in(text))

    def _assert_source(self, *expected: str) -> None:
        """Compare every file diagnostic, its reason and the CLI exit status."""
        status, text = self.run_doctor()
        assert_that("UNKNOWN scope:", is_in(text))
        lines = [line for line in text.splitlines() if " Darwin source: " in line]
        if not expected:
            assert_that(len(lines), equal_to(1))
            assert_that("PASS Darwin source: required files", is_in(lines[0]))
            assert_that("no Nix evaluation", is_in(lines[0]))
        else:
            actual = [line.replace(" Darwin source: ", " ") for line in lines]
            assert_that(sorted(actual), equal_to(sorted(expected)))
        failed = any(item.startswith("FAIL ") for item in expected)
        assert_that(status, equal_to(int(failed)))

    def test_darwin_source_checks_files_only(self) -> None:
        """DAR-003/106: syntax and effective values belong to lint and eval."""
        for name in ("flake.nix", "hosts/darwin.nix", "modules/darwin/disk-watch.nix"):
            (self.root / "nix" / name).write_text("{ invalid")
        with patch("pwd.getpwuid", side_effect=AssertionError("no account lookup")):
            self._assert_source()

    def test_darwin_source_blank_collector(self) -> None:
        """DAR-105: an empty script cannot supply the launch agent."""
        script = "nix/modules/darwin/disk-watch.pl"
        (self.root / script).write_text(" \n")
        self._assert_source(f"FAIL {script}: empty collector")

    def test_darwin_source_independent_errors(self) -> None:
        """DAR-205/307/403/404: preserve errors in either order."""
        original = Path.open
        first = "nix/flake.nix"
        last = "nix/modules/darwin/disk-watch.pl"

        def guarded(path: Path, *args: object, **kwargs: object) -> object:
            if path == self.root / denied:
                raise PermissionError
            return original(path, *args, **kwargs)

        for denied, missing in ((first, last), (last, first), ("nix/flake.lock", last)):
            with self.subTest(denied=denied), patch.object(Path, "open", guarded):
                unknown = f"UNKNOWN {denied}: permission denied"
                self._assert_source(unknown)
                path = self.root / missing
                path.unlink()
                try:
                    self._assert_source(unknown, f"FAIL {missing}: missing file")
                finally:
                    shutil.copyfile(ROOT / missing, path)

    def test_darwin_source_redirected_parent(self) -> None:
        """DAR-102/302: reject links even if the target is a valid module."""
        hosts = self.root / "nix/hosts"
        target = hosts.rename(self.home / "copy")
        hosts.symlink_to(target)
        self._assert_source("FAIL nix/hosts/darwin.nix: symbolic link")
        assert_that(hosts.readlink(), equal_to(target))

    def test_darwin_source_requires_regular_files(self) -> None:
        """Reject a directory even for a file checked only for presence."""
        lock = self.root / "nix/flake.lock"
        lock.unlink()
        lock.mkdir()
        self._assert_source("FAIL nix/flake.lock: not a regular file")

    def test_darwin_source_offline_checkout(self) -> None:
        """DAR-001 to DAR-005: no network, Nix or changes to source files."""
        files = [p for p in (self.root / "nix").rglob("*") if p.is_file()]
        before = {p: p.read_bytes() for p in files}
        with patch("socket.socket", side_effect=AssertionError("must stay offline")):
            self._assert_source()
        for path, content in before.items():
            assert_that(path.is_symlink(), equal_to(obj=False))
            assert_that(path.read_bytes(), equal_to(content))

    def test_darwin_source_missing_files(self) -> None:
        """DAR-101/301: each of the required files is independently checked."""
        for path in sorted((self.root / "nix").rglob("*")):
            if path.is_file():
                with self.subTest(name=path.name):
                    content = path.read_bytes()
                    try:
                        path.unlink()
                        self._assert_source(
                            f"FAIL {path.relative_to(self.root)}: missing file",
                        )
                    finally:
                        path.write_bytes(content)

    def test_darwin_source_rejects_redirected_module(self) -> None:
        """Even an otherwise valid module must be a regular checkout file."""
        module = Path("nix/modules/darwin/disk-watch.nix")
        (self.root / module).unlink()
        (self.root / module).symlink_to(ROOT / module)
        self._assert_source(f"FAIL {module}: symbolic link")

    def test_unconfirmed_zdotdir_skips_home_loaders(self) -> None:
        """Reject ambiguous locations even when lexical normalization gives HOME."""
        for value in (
            "",
            ".",
            str(self.home / "missing/.."),
            str(self.home / ".zshenv/.."),
        ):
            with self.subTest(zdotdir=value):
                self.env["ZDOTDIR"] = value
                status, text = self.run_doctor()
                assert_that(status, equal_to(0), str(text))
                assert_that("UNKNOWN .zshenv:", is_in(text))
                assert_that("UNKNOWN .zprofile:", is_in(text))

    def test_zdotdir_link_to_home_is_valid(self) -> None:
        """A directory alias may select the same home as the default."""
        alias = self.home / "home-alias"
        alias.symlink_to(self.home, target_is_directory=True)
        self.env["ZDOTDIR"] = str(alias)
        status, text = self.run_doctor()
        assert_that(status, equal_to(0), str(text))
        assert_that("PASS .zshenv:", is_in(text))
        assert_that("PASS .zprofile:", is_in(text))

    def test_explicit_home_reports_missing_loader(self) -> None:
        """Keep missing loader failures distinct from an unknown ZDOTDIR."""
        self.env["ZDOTDIR"] = str(self.home)
        (self.home / ".zprofile").unlink()
        status, text = self.run_doctor()
        assert_that(status, equal_to(1), str(text))
        assert_that("PASS .zshenv:", is_in(text))
        assert_that("FAIL .zprofile:", is_in(text))

    def test_home_loaders_are_checked_without_reading_redirected_or_private_files(
        self,
    ) -> None:
        """Verify loader checks skip redirected and private files."""
        (self.home / ".zshrc").write_text("private contents must not be read")
        (self.home / ".zshenv").unlink()
        (self.home / ".zshenv").symlink_to(self.home / ".zshrc")
        original = os.open

        def guarded(path: Path | str, *args: object, **kwargs: object) -> int:
            if Path(path).is_absolute():
                assert_that(Path(path).resolve(), not_(equal_to(self.home / ".zshrc")))
            return original(path, *args, **kwargs)

        with patch.object(os, "open", guarded):
            status, text = self.run_doctor()
        assert_that(status, equal_to(0), str(text))
        assert_that("UNKNOWN .zshenv:", is_in(text))
        assert_that("PASS .zprofile:", is_in(text))

    def test_managed_and_registered_launch_agent_are_distinct_checks(self) -> None:
        """Verify managed and registered launch agent are distinct checks."""
        store = self.home / "store"
        generation = store / "reviewed-darwin-system"
        label = "org.nixos.dotfiles-disk-watch"
        plist = generation / "user/Library/LaunchAgents" / (label + ".plist")
        plist.parent.mkdir(parents=True)
        (generation / "activate").touch()
        payload = (self.root / "nix/modules/darwin/disk-watch.pl").read_text()
        plist.write_bytes(
            plistlib.dumps(
                {
                    "Label": label,
                    "ProcessType": "Background",
                    "ProgramArguments": ["/usr/bin/perl", "-e", payload],
                    "StartCalendarInterval": {"Weekday": 1, "Hour": 10, "Minute": 0},
                },
            ),
        )
        current, profile = (self.home / name for name in ("current", "profile"))
        for link in (current, profile):
            link.symlink_to(generation)
        installed = self.home / "Library/LaunchAgents" / plist.name
        installed.parent.mkdir(parents=True)
        shutil.copyfile(plist, installed)
        paths = {
            "DARWIN_STORE": store,
            "DARWIN_CURRENT": current,
            "DARWIN_PROFILE": profile,
        }
        response = subprocess.CompletedProcess([], 0, f"\tpath = {installed}\n", "")
        uid = os.getuid()

        def check(expected: int, *prefixes: str) -> None:
            lines = []
            status = diagnose(
                self.root,
                self.home,
                self.env,
                lines.append,
                lines.append,
            )
            assert_that(status, equal_to(expected))
            for prefix in prefixes:
                assert_that(
                    any(line.startswith(prefix) for line in lines),
                    equal_to(obj=True),
                    prefix,
                )

        with (
            patch.multiple("lib.doctor.darwin", **paths),
            patch.object(sys, "platform", "darwin"),
            patch(
                "pwd.getpwuid",
                return_value=SimpleNamespace(
                    pw_dir=str(self.home),
                    pw_name="fixture-user",
                ),
            ),
            patch("subprocess.run", return_value=response) as launchctl,
        ):
            check(
                0,
                "PASS Darwin source:",
                "PASS Darwin generation:",
                "PASS disk-watch plist:",
                "PASS disk-watch launchd:",
                "PASS disk-watch launchd source:",
            )
            assert_that(
                launchctl.call_args.args[0],
                equal_to(["/bin/launchctl", "print", f"gui/{uid}/{label}"]),
            )
            with patch("pwd.getpwuid", side_effect=KeyError):
                launchctl.reset_mock()
                check(0, "PASS Darwin source:", "UNKNOWN disk-watch launchd:")
                launchctl.assert_not_called()
            flake = self.root / "nix/flake.nix"
            flake.unlink()
            check(
                1,
                "FAIL Darwin source:",
                "PASS disk-watch generation:",
                "PASS disk-watch launchd source:",
            )
            shutil.copyfile(ROOT / "nix/flake.nix", flake)
            installed.write_bytes(b'<?xml version="1.0"?><plist>')
            check(0, "UNKNOWN disk-watch plist:")
            installed.unlink()
            check(1, "FAIL disk-watch plist:")
            shutil.copyfile(plist, installed)
            plist.unlink()
            check(
                0,
                "WARN disk-watch generation:",
                "PASS disk-watch launchd:",
                "WARN disk-watch launchd source:",
            )
            response.returncode = 113
            response.stderr = "Could not find domain for"
            check(0, "UNKNOWN disk-watch launchd:")

    def test_relative_xdg_uses_home_shims(self) -> None:
        """A relative XDG directory must not make lookup depend on the checkout."""
        self.env.update(XDG_DATA_HOME="relative", MISE_DATA_DIR="")
        assert_that(self.run_doctor()[0], equal_to(0))
        self.env["MISE_DATA_DIR"] = "relative/mise"
        assert_that(self.run_doctor()[0], equal_to(0))

    def test_xdg_mise_data(self) -> None:
        """An empty override falls back to XDG, an explicit override wins."""
        xdg = self.home / "xdg data"
        xdg.mkdir()
        data = xdg / "mise"
        self.data.rename(data)
        self.env.update(
            PATH=f"{self.wrapper.parent}:{data}/shims",
            XDG_DATA_HOME=f"{xdg}///",
            MISE_DATA_DIR="",
        )
        assert_that(self.run_doctor()[0], equal_to(0))
        self.env["MISE_DATA_DIR"] = "relative/mise"
        assert_that(self.run_doctor()[0], equal_to(0))
        self.env.update(MISE_DATA_DIR=str(data), XDG_DATA_HOME=str(self.home))
        assert_that(self.run_doctor()[0], equal_to(0))

    def test_read_only_success_and_unknown_scope(self) -> None:
        """Verify read only success and unknown scope."""
        before = sorted(str(p.relative_to(self.home)) for p in self.home.rglob("*"))
        with (
            patch.object(Path, "mkdir", side_effect=AssertionError("must not mkdir")),
            patch.object(
                Path,
                "write_text",
                side_effect=AssertionError("must not write"),
            ),
        ):
            status, text = self.run_doctor()
        assert_that(status, equal_to(0))
        for name in ("node", "npm", "npx"):
            assert_that(
                f"PASS {name}: PATH selects expected entry: repo/bin/mise-cli/{name}",
                is_in(text),
            )
        assert_that("UNKNOWN scope:", is_in(text))
        assert_that(
            before,
            equal_to(
                sorted(str(p.relative_to(self.home)) for p in self.home.rglob("*")),
            ),
        )

    def test_path_inventory_deduplicates_aliases_and_redacts_names(self) -> None:
        """Verify path inventory deduplicates aliases and redacts names."""
        private = self.home / "private directory"
        private.mkdir()
        alias = self.home / "private alias"
        alias.symlink_to(private)
        cmd = private / "unlisted-private-command"
        cmd.write_text("never run")
        cmd.chmod(0o700)
        (private / "node").symlink_to(cmd)
        (private / "broken-private-link").symlink_to(private / "gone")
        self.env["PATH"] += f":{private}:{alias}:{private}:{private}/gone:{cmd}"
        status, text = self.run_doctor()
        assert_that(status, equal_to(0), str(text))
        assert_that("entries=7 unique_dirs=3", is_in(text))
        assert_that("duplicates=2", is_in(text))
        assert_that("node=1,2,3", is_in(text))
        assert_that("WARN PATH[4]: same directory as PATH[3]", is_in(text))
        assert_that("WARN PATH[5]: same directory as PATH[3]", is_in(text))
        assert_that("WARN PATH[6]: missing directory", is_in(text))
        assert_that("WARN PATH[7]: not a directory", is_in(text))
        assert_that("WARN PATH[3]: dangling links=1", is_in(text))
        assert_that(str(self.home), not_(is_in(text)))
        assert_that("private-", not_(is_in(text)))

    def test_path_unsafe_components_and_incomplete_scan(self) -> None:
        """Verify path unsafe components and incomplete scan."""
        public = self.home / "shared"
        public.mkdir()
        public.chmod(0o777)
        self.env["PATH"] += f"::relative-private:{public}"
        original = os.scandir

        def guarded(directory: Path) -> object:
            if Path(directory) == public:
                msg = "private scan error"
                raise PermissionError(msg)
            return original(directory)

        with patch("os.scandir", guarded):
            status, text = self.run_doctor()
        assert_that(status, equal_to(0), str(text))
        assert_that("WARN PATH[3]: empty", is_in(text))
        assert_that("WARN PATH[4]: relative", is_in(text))
        assert_that("WARN PATH[5]: world-writable", is_in(text))
        assert_that("UNKNOWN PATH[5]:", is_in(text))
        assert_that(
            "private",
            not_(
                is_in("\n".join(line for line in text.splitlines() if "PATH[" in line)),
            ),
        )

    def test_path_unknown_directory_does_not_abort_lookup(self) -> None:
        """Verify path unknown directory does not abort lookup."""
        loop = self.home / "private-loop"
        loop.symlink_to(loop)
        self.env["PATH"] = f"{loop}:" + self.env["PATH"]
        status, text = self.run_doctor()
        assert_that(status, equal_to(0), str(text))
        assert_that("UNKNOWN PATH[1]: directory metadata unavailable", is_in(text))
        assert_that("PASS node: PATH selects expected entry", is_in(text))
        assert_that("private-loop", not_(is_in(text)))

    def test_unset_path_is_not_a_current_directory_inventory(self) -> None:
        """Verify unset path is not a current directory inventory."""
        del self.env["PATH"]
        status, text = self.run_doctor()
        assert_that(status, equal_to(1), str(text))
        assert_that("WARN PATH: unset", is_in(text))
        assert_that("PATH inventory: entries=0 unique_dirs=0", is_in(text))
        assert_that("FAIL node: not found on inherited PATH", is_in(text))

    def test_path_warning_names_the_declared_tool(self) -> None:
        """Use the mise key even when the install folder uses a different name."""
        directory = self.data / "installs/npm-openwiki/0.4.0/bin"
        directory.mkdir(parents=True, exist_ok=True)
        self.env["PATH"] += ":" + str(directory)
        _, text = self.run_doctor()
        assert_that("npm:openwiki differs from global mise declaration", is_in(text))

    def test_path_version_comparison_respects_tool_and_multiple_versions(self) -> None:
        """Verify path version comparison respects tool and multiple versions."""
        self.config.write_text(self.config.read_text() + 'lean=["4.36.0","4.35.0"]\n')
        for name in ("node/24.13.1/bin", "lean/4.35.0/lean-bin", "node/24.24.0/bin"):
            directory = self.data / "installs" / name
            directory.mkdir(parents=True, exist_ok=True)
            self.env["PATH"] += ":" + str(directory)
        status, text = self.run_doctor()
        assert_that(status, equal_to(0), str(text))
        assert_that(
            "WARN PATH[3]: node differs from global mise declaration",
            is_in(text),
        )
        assert_that("WARN PATH[4]", not_(is_in(text)))
        assert_that("WARN PATH[5]", not_(is_in(text)))
        assert_that("mise_dirs=3", is_in(text))

    def test_old_package_shadow_warns_without_reading_its_metadata(self) -> None:
        """Verify old package shadow warns without reading its metadata."""
        old = self.data / "installs/node/24.13.1"
        command = old / "bin/openwiki"
        command.parent.mkdir(parents=True)
        command.write_text("#!/bin/sh\nexit 99\n")
        command.chmod(0o700)
        meta = old / "lib/node_modules/openwiki/package.json"
        meta.parent.mkdir(parents=True)
        meta.write_text(json.dumps({"name": "openwiki", "version": "0.6.1"}))
        self.env["PATH"] = str(command.parent) + ":" + self.env["PATH"]
        status, text = self._run_without_reading(meta)
        assert_that(status, equal_to(0))
        assert_that("WARN openwiki: another PATH entry takes precedence", is_in(text))
        assert_that(str(old), not_(is_in(text)))

    def test_node_install_precedence_may_be_project_override(self) -> None:
        """Verify node install precedence may be project override."""
        project_node = self.data / "installs/node/22.0.0/bin/node"
        project_node.parent.mkdir(parents=True)
        project_node.symlink_to(self.node)
        self.env["PATH"] = f"{project_node.parent}:{self.env['PATH']}"
        status, text = self.run_doctor()
        assert_that(status, equal_to(0), str(text))
        assert_that("WARN node: another PATH entry takes precedence", is_in(text))
        assert_that("UNKNOWN scope: project overrides", is_in(text))
        assert_that(str(project_node), not_(is_in(text)))

    def test_node_shims_are_checked_individually(self) -> None:
        """Verify node shims are checked individually."""
        (self.shim.parent / "npm").unlink()
        status, text = self.run_doctor()
        assert_that(status, equal_to(1), str(text))
        assert_that("FAIL npm: mise shim missing", is_in(text))
        assert_that("PASS npx: PATH selects expected entry", is_in(text))

    def test_invalid_declaration_and_broken_entry_fail(self) -> None:
        """Verify invalid declaration and broken entry fail."""
        self.config.write_text('[tools]\nnode="latest"\n"npm:openwiki"="0.5.2"\n')
        self.shim.unlink()
        self.shim.symlink_to(self.home / "missing")
        status, text = self.run_doctor()
        assert_that(status, equal_to(1))
        assert_that("invalid fixed version", is_in(text))
        assert_that("mise shim missing", is_in(text))

    def test_external_metadata_not_read(self) -> None:
        """Verify external metadata not read."""
        meta = (
            self.data / "installs/npm-openwiki/0.5.2/node_modules/openwiki/package.json"
        )
        meta.unlink()
        meta.symlink_to(self.home / "private.json")
        (self.home / "private.json").write_text("DO NOT READ")
        status, text = self._run_without_reading(meta)
        assert_that(status, equal_to(0))
        assert_that("outside managed installations; not read", is_in(text))
        assert_that("DO NOT READ", not_(is_in(text)))

    def test_entrypoint_never_creates_activation_state(self) -> None:
        """Verify entrypoint never creates activation state."""
        result = run_process(
            [sys.executable, "-I", "-B", str(self.root / "bin/dotfiles"), "doctor"],
            check=False,
            cwd=self.home,
            env=self.env,
            capture_output=True,
            text=True,
        )
        assert_that(result.returncode, equal_to(0), str(result.stderr))
        assert_that(result.stderr, equal_to(""))
        assert_that("Summary:", is_in(result.stdout))
        assert_that(bool((self.home / ".local/state").exists()), equal_to(obj=False))
        assert_that(bool(list(self.root.rglob("__pycache__"))), equal_to(obj=False))
        (self.root / "lib/tool_versions.py").unlink()
        result = run_process(
            [sys.executable, "-I", "-B", str(self.root / "bin/dotfiles"), "doctor"],
            check=False,
            cwd=self.home,
            env=self.env,
            capture_output=True,
            text=True,
        )
        assert_that(result.returncode, equal_to(2))
        assert_that("ERROR doctor: diagnostic could not complete", is_in(result.stderr))
        assert_that("ERROR doctor:", not_(is_in(result.stdout)))

    def test_lib_node_modules_layout(self) -> None:
        """Verify lib node modules layout."""
        install = self.data / "installs/npm-openwiki/0.5.2"
        source = install / "node_modules/openwiki/package.json"
        target = install / "lib/node_modules/openwiki/package.json"
        target.parent.mkdir(parents=True)
        source.rename(target)
        status, text = self.run_doctor()
        assert_that(status, equal_to(0))
        assert_that("declared package version 0.5.2; declaration 0.5.2", is_in(text))
        assert_that(
            "openwiki: declared package metadata unavailable",
            not_(is_in(text)),
        )

    def test_both_layouts_are_checked(self) -> None:
        """Verify both layouts are checked."""
        target = (
            self.data
            / "installs/npm-openwiki/0.5.2/lib/node_modules/openwiki/package.json"
        )
        target.parent.mkdir(parents=True)
        target.write_text(json.dumps({"name": "openwiki", "version": "0.6.1"}))
        status, text = self.run_doctor()
        assert_that(status, equal_to(0))
        assert_that("WARN openwiki: declared package version 0.6.1", is_in(text))

    def test_asyncapi_scoped_package_and_entry(self) -> None:
        """Verify asyncapi scoped package and entry."""
        self.config.write_text(
            self.config.read_text() + '"npm:@asyncapi/cli"="6.3.1"\n',
        )
        meta = (
            self.data
            / "installs/npm-asyncapi-cli/6.3.1/lib/node_modules"
            / "@asyncapi/cli/package.json"
        )
        meta.parent.mkdir(parents=True)
        meta.write_text(json.dumps({"name": "@asyncapi/cli", "version": "6.3.1"}))
        for file in (self.root / "bin/mise-cli/asyncapi", self.data / "shims/asyncapi"):
            file.write_text("#!/bin/sh\nexit 99\n")
            file.chmod(0o700)
        status, text = self.run_doctor()
        assert_that(status, equal_to(0))
        assert_that("PASS asyncapi: PATH selects expected entry", is_in(text))
        assert_that("declared package version 6.3.1; declaration 6.3.1", is_in(text))

    def migrated_fixture(self) -> Path:
        """Create a fixture representing a migrated tool installation."""
        self.config.write_text(
            self.config.read_text() + '"npm:@googleworkspace/cli"="0.22.5"\n',
        )
        base = (
            self.data
            / "installs/npm-googleworkspace-cli/0.22.5/lib/node_modules"
            / "@googleworkspace/cli"
        )
        base.mkdir(parents=True)
        (base / "package.json").write_text(
            json.dumps(
                {
                    "name": "@googleworkspace/cli",
                    "version": "0.22.5",
                    "bin": {"gws": "run.js"},
                },
            ),
        )
        target = base / "run.js"
        target.write_text("must never execute")
        target.chmod(0o700)
        entry = base.parents[3] / "bin/gws"
        entry.parent.mkdir()
        entry.symlink_to(target)
        for entry in (self.root / "bin/mise-cli/gws", self.data / "shims/gws"):
            entry.write_text("#!/bin/sh\nexit 99\n")
            entry.chmod(0o700)
        return base

    def test_migrated_package_entry_without_execution(self) -> None:
        """Verify migrated package entry without execution."""
        self.migrated_fixture()
        status, text = self.run_doctor()
        assert_that(status, equal_to(0))
        assert_that("PASS gws: PATH selects expected entry", is_in(text))
        assert_that("PASS gws: installed entry matches package mapping", is_in(text))

    def test_migrated_install_redirect_after_metadata_read(self) -> None:
        """Do not trust a new installation root when matching command entries."""
        base = self.migrated_fixture()
        install = base.parents[3]
        moved = self.home / "redirected"
        original = Path.read_text

        def redirect(path: Path, *args: object, **kwargs: object) -> str:
            text = original(path, *args, **kwargs)
            if path == base.resolve() / "package.json":
                install.rename(moved)
                install.symlink_to(moved)
            return text

        with patch.object(Path, "read_text", redirect):
            _, text = self.run_doctor()
        assert_that("PASS gws: installed entry matches", not_(is_in(text)))
        assert_that("UNKNOWN gws: command target outside package", is_in(text))

    def test_scoped_npm_bin_wrapper_needs_package_target(self) -> None:
        """Verify scoped npm bin wrapper needs package target."""
        base = self.migrated_fixture()
        (base.parents[3] / "bin/gws").unlink()
        new = base.parents[3] / "node_modules/@googleworkspace/cli"
        new.parent.mkdir(parents=True)
        base.rename(new)
        entry = new.parents[1] / ".bin/gws"
        entry.parent.mkdir()
        entry.write_text("#!/bin/sh\nexit 99\n")
        entry.chmod(0o700)
        status, text = self.run_doctor()
        assert_that(status, equal_to(0), str(text))
        assert_that(
            "PASS gws: installed wrapper and package command target exist",
            is_in(text),
        )
        (new / "run.js").unlink()
        status, text = self.run_doctor()
        assert_that(status, equal_to(1), str(text))
        assert_that("FAIL gws: installed entry missing", is_in(text))

    def test_missing_npm_install_and_shim_despite_repo_wrapper(self) -> None:
        """Verify missing npm install and shim despite repo wrapper."""
        self.config.write_text(self.config.read_text() + '"npm:sql-cli"="0.6.2"\n')
        shutil.copy(self.wrapper, self.wrapper.parent / "mssql")
        status, text = self.run_doctor()
        assert_that(status, equal_to(1), str(text))
        assert_that("FAIL mssql: mise shim missing", is_in(text))
        assert_that(
            "WARN mssql: declared installation directory "
            "not found; repo wrapper has no usable shim",
            is_in(text),
        )

    def test_migrated_wrong_entry_fails(self) -> None:
        """Verify migrated wrong entry fails."""
        base = self.migrated_fixture()
        entry = base.parents[3] / "bin/gws"
        entry.unlink()
        entry.symlink_to(self.node)
        status, text = self.run_doctor()
        assert_that(status, equal_to(1))
        assert_that("FAIL gws: installed entry missing or does not match", is_in(text))

    def test_migrated_metadata_escape_not_read(self) -> None:
        """Verify migrated metadata escape not read."""
        base = self.migrated_fixture()
        meta = base / "package.json"
        meta.unlink()
        secret = self.home / "private.json"
        secret.write_text("DO NOT READ")
        meta.symlink_to(secret)
        status, text = self._run_without_reading(secret)
        assert_that(status, equal_to(0))
        assert_that("outside managed installations; not read", is_in(text))

    def test_bundled_corepack_invalid_inventory(self) -> None:
        """Verify bundled corepack invalid inventory."""
        (self.root / "config/mise/retained-cli.toml").write_text(
            '[current_corepack]\nnode_version="../../private"\nversion="0.37.0"\n',
        )
        status, text = self.run_doctor()
        assert_that(status, equal_to(1))
        assert_that("invalid inventory; installations not inspected", is_in(text))

    def test_bundled_corepack_shim_and_activated_node_entry(self) -> None:
        """Verify bundled corepack shim and activated node entry."""
        (self.root / "config/mise/retained-cli.toml").write_text(
            '[current_corepack]\nnode_version="24.24.0"\nversion="0.37.0"\n',
        )
        package = self.node.parent.parent / "lib/node_modules/corepack"
        package.mkdir(parents=True)
        (package / "package.json").write_text(
            json.dumps({"name": "corepack", "version": "0.37.0", "bin": "corepack.js"}),
        )
        target = package / "corepack.js"
        target.write_text("must never execute")
        target.chmod(0o700)
        (self.node.parent / "corepack").symlink_to(target)
        (self.shim.parent / "corepack").symlink_to(target)
        self.env["PATH"] = f"{self.wrapper.parent}:{self.shim.parent}"
        status, text = self.run_doctor()
        assert_that(status, equal_to(0), str(text))
        assert_that("PASS corepack: retained package version 0.37.0", is_in(text))
        assert_that(
            "PASS corepack: PATH selects expected entry: mise/shims/corepack",
            is_in(text),
        )
        self.env["PATH"] = (
            f"{self.wrapper.parent}:{self.node.parent}:{self.shim.parent}"
        )
        status, text = self.run_doctor()
        assert_that(status, equal_to(0), str(text))
        assert_that(
            "PASS corepack: PATH selects declared installation entry",
            is_in(text),
        )

    def install_pnpm(
        self,
        *,
        storage: str = "pnpm",
        wrappers: str = False,
    ) -> tuple[Path, Path]:
        """Populate the simulated pnpm installation."""
        protected = self.root / "bin/mise-only"
        protected.mkdir()
        shutil.copy(ROOT / "bin/mise-only/pnpm", protected)
        self.env["PATH"] = f"{protected}:{self.env['PATH']}"
        self.config.write_text(self.config.read_text() + 'pnpm="10.34.9"\n')
        install = self.data / "installs" / storage / "10.34.9"
        package = install / "node_modules/pnpm"
        (package / "bin").mkdir(parents=True)
        bins = {"pnpm": "bin/pnpm.cjs", "pnpx": "bin/pnpx.cjs"}
        (package / "package.json").write_text(
            json.dumps({"name": "pnpm", "version": "10.34.9", "bin": bins}),
        )
        entry_dir = install / ("node_modules/.bin" if wrappers else "bin")
        entry_dir.mkdir()
        for name, relative in bins.items():
            target = package / relative
            target.write_text("must never execute")
            target.chmod(0o700)
            shim = self.data / "shims" / name
            shim.write_text("#!/bin/sh\nexit 99\n")
            shim.chmod(0o700)
            entry = entry_dir / name
            if wrappers:
                entry.write_text(
                    f'#!/bin/sh\nexec node "$(dirname "$0")/../pnpm/{relative}" "$@"\n',
                )
                entry.chmod(0o700)
            else:
                entry.symlink_to(target)
        return package, entry_dir

    def test_pnpm_long_name_copy_cannot_satisfy_short_name_declaration(self) -> None:
        """Verify pnpm long name copy cannot satisfy short name declaration."""
        self.install_pnpm(storage="npm-pnpm")
        status, text = self.run_doctor()
        assert_that(status, equal_to(1))
        assert_that("FAIL pnpm: declared installation directory not found", is_in(text))
        assert_that("PASS pnpm: declared package version", not_(is_in(text)))
        assert_that("PASS pnpx: declared package version", not_(is_in(text)))

    def test_pnpm_short_name_symlink_entries(self) -> None:
        """Verify pnpm short name symlink entries."""
        _, entries = self.install_pnpm()
        self.env["PATH"] = f"{self.root}/bin/mise-only:{entries}:{self.env['PATH']}"
        status, text = self.run_doctor()
        assert_that(status, equal_to(0), str(text))
        for name in ("pnpm", "pnpx"):
            assert_that(
                f"PASS {name}: installed entry matches package mapping",
                is_in(text),
            )
        assert_that(
            "PASS pnpm: PATH selects expected entry: repo/bin/mise-only/pnpm",
            is_in(text),
        )
        assert_that("PASS pnpx: PATH selects declared installation entry", is_in(text))

    def test_pnpm_regular_wrappers_and_path_override(self) -> None:
        """Verify pnpm regular wrappers and path override."""
        _, entries = self.install_pnpm(wrappers=True)
        override = self.home / "override"
        override.mkdir()
        (override / "pnpm").symlink_to(entries / "pnpm")
        self.env["PATH"] = f"{override}:{entries}:{self.env['PATH']}"
        status, text = self.run_doctor()
        assert_that(status, equal_to(1), str(text))
        for name in ("pnpm", "pnpx"):
            assert_that(
                f"PASS {name}: installed wrapper and package command target",
                is_in(text),
            )
        assert_that("FAIL pnpm: PATH bypasses required mise-only entry", is_in(text))
        assert_that("PASS pnpx: PATH selects declared installation entry", is_in(text))

    def test_pnpx_requires_own_package_command_mapping(self) -> None:
        """Verify pnpx requires own package command mapping."""
        package, _ = self.install_pnpm()
        metadata = package / "package.json"
        value = json.loads(metadata.read_text())
        value["bin"] = "bin/pnpm.cjs"
        metadata.write_text(json.dumps(value))
        status, text = self.run_doctor()
        assert_that(status, equal_to(1))
        assert_that("FAIL pnpx: package command mapping missing", is_in(text))
        assert_that("PASS pnpm: installed entry matches package mapping", is_in(text))

    def test_pnpx_requires_installed_entry_and_shim(self) -> None:
        """Verify pnpx requires installed entry and shim."""
        _, entries = self.install_pnpm(wrappers=True)
        (entries / "pnpx").unlink()
        (self.data / "shims/pnpx").unlink()
        status, text = self.run_doctor()
        assert_that(status, equal_to(1))
        assert_that("FAIL pnpx: installed entry missing or does not match", is_in(text))
        assert_that("FAIL pnpx: mise shim missing", is_in(text))
        assert_that(
            "PASS pnpm: installed wrapper and package command target",
            is_in(text),
        )

    def test_pnpm_metadata_from_another_installation_is_never_read(self) -> None:
        """Verify pnpm metadata from another installation is never read."""
        package, _ = self.install_pnpm()
        metadata = package / "package.json"
        outside = self.data / "installs/pnpm/10.33.2/package.json"
        outside.parent.mkdir()
        outside.write_text(metadata.read_text())
        metadata.unlink()
        metadata.symlink_to(outside)
        status, text = self._run_without_reading(outside)
        assert_that(status, equal_to(0), str(text))
        for name in ("pnpm", "pnpx"):
            assert_that(
                f"UNKNOWN {name}: declared package metadata "
                "outside declared installation; not read",
                is_in(text),
            )

    def test_pnpm_metadata_redirect_to_another_file_inside_installation_is_never_read(
        self,
    ) -> None:
        """Verify pnpm metadata redirects are rejected even inside the install."""
        package, _ = self.install_pnpm()
        metadata = package / "package.json"
        redirected = package / "private.json"
        metadata.rename(redirected)
        metadata.symlink_to(redirected)
        status, text = self._run_without_reading(redirected)
        assert_that(status, equal_to(0), str(text))
        for name in ("pnpm", "pnpx"):
            assert_that(
                f"UNKNOWN {name}: declared package metadata redirected; not read",
                is_in(text),
            )


if __name__ == "__main__":
    unittest.main()
