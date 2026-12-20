# Copyright (c) 2026 frank30941
"""Check mise declarations, shims and tool installations."""

import os
import tomllib
from collections.abc import Callable, Mapping
from pathlib import Path

from lib.doctor.packages import PackageChecks
from lib.doctor.paths import TOOL_SPECS, check_path_health, executable


class ToolChecks:
    """Compare local mise installations and PATH against repo declarations."""

    def __init__(
        self,
        root: Path,
        data: Path,
        env: Mapping[str, str],
        report: Callable,
        check_version: Callable,
    ) -> None:
        """Use the caller's environment and reporting callbacks."""
        self.root = root
        self.data = data
        self.installs = data / "installs"
        self.env = env
        self.report = report
        self.check_version = check_version
        self.packages = PackageChecks(self.installs, report, check_version)

    def _lookup(self, name: str) -> Path | None:
        # Empty PATH components mean the current directory, just as in a shell.
        if "PATH" not in self.env:
            return None
        for directory in self.env["PATH"].split(os.pathsep):
            path = Path(directory or ".") / name
            try:
                if executable(path):
                    return path.absolute()
            except OSError:
                # An inaccessible candidate must not abort other diagnostics.
                continue
        return None

    def _check_path(
        self,
        name: str,
        expected: Path,
        label: str,
        installed_entries: tuple = (),
    ) -> None:
        actual = self._lookup(name)
        if actual is None:
            self.report("FAIL", name, "not found on inherited PATH")
        elif actual == expected.absolute():
            self.report("PASS", name, "PATH selects expected entry: " + label)
        elif actual in installed_entries:
            self.report("PASS", name, "PATH selects declared installation entry")
        else:
            # Caller paths may contain private data.
            self.report(
                "WARN",
                name,
                "another PATH entry takes precedence; may be an intentional override",
            )

    def _check_shim(self, name: str, shim: Path) -> None:
        if not executable(shim):
            self.report("FAIL", name, "mise shim missing, broken or not executable")
        elif (
            shim.is_symlink()
            and shim.resolve() == Path("/opt/homebrew/bin/mise").resolve()
        ):
            self.report("PASS", name, "shim points to expected mise provider")
        else:
            self.report(
                "UNKNOWN",
                name,
                "shim exists; provider not confirmed without execution",
            )

    def _inspect_corepack(self, inventory: Path) -> None:
        """Inspect Corepack bundled with the pinned Node version."""
        if not inventory.resolve().is_relative_to(
            (self.root / "config/mise").resolve(),
        ):
            self.report("FAIL", "retained CLI", "inventory outside repo; not read")
            return
        current = tomllib.loads(inventory.read_text()).get("current_corepack", {})
        try:
            node_version = current.get("node_version")
            version = current.get("version")
            for value in (node_version, version):
                self._version(value)
        except (TypeError, ValueError, AttributeError):
            self.report(
                "FAIL",
                "retained CLI",
                "invalid inventory; installations not inspected",
            )
            return

        name = "corepack"
        shim = self.data / "shims" / name
        self._check_shim(name, shim)
        entries = self.packages.check_corepack_install(name, node_version, version)
        self._check_path(name, shim, "mise/shims/corepack", entries)

    def inspect(self, tools: dict, emit: Callable) -> None:
        """Check configured tools against the inherited PATH and local metadata."""
        migrated = {"adr", "gitnexus", "gws", "yarn", "yarnpkg"}
        check_path_health(self.env, self.installs, self.report, tools, emit)
        for name, spec in TOOL_SPECS.items():
            self._tool(name, spec, tools, migrated)
        inventory = self.root / "config/mise/retained-cli.toml"
        if inventory.exists() or inventory.is_symlink():
            self._inspect_corepack(inventory)

    def _tool(self, name: str, spec: tuple, tools: dict, migrated: set) -> None:
        key, install_name, package = spec
        declaration = tools.get(key)
        version = (
            declaration.get("version") if isinstance(declaration, dict) else declaration
        )
        if not isinstance(version, str):
            self.report("UNKNOWN", name, "single declared version unavailable")
            return
        # Do not use malformed declarations as file paths.
        try:
            self.check_version(version)
        except ValueError:
            return
        install = self.installs / install_name / version
        shim = self.data / "shims" / name
        self._check_shim(name, shim)
        if name in ("uv", "pnpm"):
            wrapper = self.root / "bin/mise-only" / name
            if not executable(wrapper):
                self.report(
                    "FAIL",
                    name,
                    "required mise-only entry missing, broken or not executable",
                )
            elif self._lookup(name) != wrapper.absolute():
                self.report("FAIL", name, "PATH bypasses required mise-only entry")
            else:
                self.report(
                    "PASS",
                    name,
                    "PATH selects expected entry: repo/bin/mise-only/" + name,
                )
        if install_name == "pnpm":
            entries = self.packages.check_entries(name, install, version, package)
            if name == "pnpx":
                self._check_path(name, shim, "mise/shims/pnpx", entries)
            return
        self._installation(name, key, install, shim)
        if name in migrated:
            self.packages.check_entries(name, install, version, package)
        elif package:
            self.packages.metadata(name, install, version, package)

    def _installation(self, name: str, key: str, install: Path, shim: Path) -> None:
        if name not in ("npm", "npx"):
            if install.is_dir():
                self.report(
                    "PASS",
                    name,
                    "declared installation directory exists (not binary verification)",
                )
            elif key.startswith("npm:") and not executable(shim):
                self.report(
                    "WARN",
                    name,
                    "declared installation directory not "
                    "found; repo wrapper has no usable shim",
                )
            else:
                self.report(
                    "WARN",
                    name,
                    "declared installation directory "
                    "not found; backend layout may differ",
                )
        if name == "node" and not executable(install / "bin/node"):
            self.report(
                "FAIL",
                name,
                "declared installation entry missing, broken or not executable",
            )
        if key == "node" or key.startswith("npm:"):
            wrapper = self.root / "bin/mise-cli" / name
            if not executable(wrapper):
                self.report(
                    "FAIL",
                    name,
                    "expected command entry missing, broken or not executable",
                )
            self._check_path(name, wrapper, "repo/bin/mise-cli/" + name)

    def _version(self, value: object) -> None:
        if not isinstance(value, str):
            raise TypeError
        self.check_version(value)


def _read_declarations(file: Path) -> dict:
    entries = tomllib.loads(file.read_text()).get("tools", {})
    if not isinstance(entries, dict):
        raise TypeError
    return entries


def declarations(
    root: Path,
    check_version: Callable,
    report: Callable,
    counts: dict,
) -> dict:
    """Read fixed version declarations from the repo mise configuration."""
    tools = {}
    files = sorted((root / "config/mise").rglob("*.toml"))
    if not files:
        report("FAIL", "declarations", "no repo mise TOML files")
    for file in files:
        if not file.resolve().is_relative_to((root / "config/mise").resolve()):
            report(
                "FAIL",
                file.name,
                "declaration points outside repo mise directory; not read",
            )
            continue
        try:
            entries = _read_declarations(file)
            for name, value in entries.items():
                try:
                    check_version(value)
                except ValueError:
                    report("FAIL", name, "invalid fixed version declaration")
                if name in tools:
                    report(
                        "WARN",
                        name,
                        "duplicate declaration; effective precedence not evaluated",
                    )
                tools[name] = value
        except (OSError, TypeError, ValueError):
            report("FAIL", file.name, "cannot read or parse repo declaration")
    if files and not counts["FAIL"]:
        report("PASS", "declarations", f"{len(tools)} fixed tool declarations checked")
    return tools
