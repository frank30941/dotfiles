# Copyright (c) 2026 frank30941
"""Validate npm packages and Corepack entries."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from lib.doctor.paths import executable


@dataclass
class PackageChecks:
    """Inspect npm metadata and installed command targets without running them."""

    installs: Path
    report: Callable
    check_version: Callable

    def _read_package(self, meta: Path, package: str) -> dict:
        if not meta.is_file():
            raise ValueError
        value = json.loads(meta.read_text())
        found = value.get("version")
        if not isinstance(found, str) or value.get("name") != package:
            raise ValueError
        self.check_version(found)
        return value

    def check_entries(
        self,
        name: str,
        install: Path,
        version: str,
        package: str,
    ) -> set:
        """Verify entries confined to the declared installation."""
        install_root = install.resolve()
        if install_root != self.installs.resolve() / install.parent.name / version:
            self.report(
                "UNKNOWN",
                name,
                "declared installation points elsewhere; not inspected",
            )
            return set()
        if not install.is_dir():
            self.report("FAIL", name, "declared installation directory not found")
            return set()

        return self.metadata(
            name,
            install,
            version,
            package,
            install_root=install_root,
        )

    def _metadata_path(
        self,
        name: str,
        meta: Path,
        install_root: Path | None,
    ) -> Path | None:
        package_root = meta.parent
        if install_root is not None:
            package_root = package_root.resolve()
        resolved = meta.resolve()
        if not resolved.is_relative_to(self.installs.resolve()):
            reason = "outside managed installations"
        elif install_root is None:
            return resolved
        elif not package_root.is_relative_to(
            install_root,
        ) or not resolved.is_relative_to(install_root):
            reason = "outside declared installation"
        elif resolved != package_root / "package.json":
            reason = "redirected"
        else:
            return resolved
        self.report("UNKNOWN", name, f"declared package metadata {reason}; not read")
        return None

    def metadata(
        self,
        name: str,
        install: Path,
        version: str,
        package: str,
        *,
        install_root: Path | None = None,
    ) -> set:
        """Inspect both npm layouts and verify entries for managed commands."""
        entries = set()
        layouts = [
            install / prefix / package / "package.json"
            for prefix in ("node_modules", "lib/node_modules")
        ]
        present = [meta for meta in layouts if meta.exists() or meta.is_symlink()]
        if not present:
            self.report("UNKNOWN", name, "declared package metadata unavailable")
        for meta in present:
            resolved = self._metadata_path(name, meta, install_root)
            if resolved is None:
                continue
            try:
                value = self._read_package(resolved, package)
            except (OSError, ValueError, AttributeError):
                self.report(
                    "UNKNOWN",
                    name,
                    "declared package metadata invalid; contents not displayed",
                )
                continue
            found = value["version"]
            self.report(
                "PASS" if found == version else "WARN",
                name,
                f"declared package version {found}; declaration {version}",
            )
            if install_root is not None:
                wrapper = meta.parents[len(Path(package).parts)] / ".bin" / name
                matched = self._match_entries(
                    name,
                    value,
                    install_root=install_root,
                    package_root=resolved.parent,
                    candidates=(install / "bin" / name, wrapper),
                )
                if found == version:
                    entries.update(matched)
        return entries

    def _match_entries(
        self,
        name: str,
        value: dict,
        *,
        install_root: Path,
        package_root: Path,
        candidates: tuple[Path, Path],
    ) -> set:
        # Keep the roots validated before reading metadata, even if links change.
        package = value["name"]
        bins = value.get("bin")
        if isinstance(bins, str):
            bins = {package.rsplit("/", maxsplit=1)[-1]: bins}
        relative = bins.get(name) if isinstance(bins, dict) else None
        if not isinstance(relative, str) or not relative:
            self.report("FAIL", name, "package command mapping missing")
            return set()
        target = (package_root / relative).resolve()
        if not target.is_relative_to(package_root):
            self.report(
                "UNKNOWN",
                name,
                "command target outside package; not inspected",
            )
            return set()
        matched = set()
        _, wrapper = candidates
        for entry in candidates:
            resolved = entry.resolve()
            if not resolved.is_relative_to(install_root) or not executable(entry):
                continue
            if entry.is_symlink() and resolved == target:
                self.report(
                    "PASS",
                    name,
                    "installed entry matches package "
                    "mapping (not runtime verification)",
                )
                matched.add(entry)
            elif entry == wrapper and not entry.is_symlink() and target.is_file():
                self.report(
                    "PASS",
                    name,
                    "installed wrapper and package command "
                    "target exist (wrapper contents not inspected)",
                )
                matched.add(entry)
        if not matched:
            self.report(
                "FAIL",
                name,
                "installed entry missing or does not match package mapping",
            )
        return matched

    def check_corepack_install(
        self,
        name: str,
        node_version: str,
        version: str,
    ) -> tuple:
        """Verify the Corepack installation bundled with Node."""
        prefix = self.installs / "node" / node_version
        meta = prefix / "lib/node_modules/corepack/package.json"
        if not prefix.resolve().is_relative_to(
            self.installs.resolve(),
        ) or not meta.resolve().is_relative_to(prefix.resolve()):
            self.report(
                "UNKNOWN",
                name,
                "retained metadata outside expected installation; not read",
            )
            return ()
        try:
            value = self._read_package(meta.resolve(), name)
        except (OSError, ValueError, AttributeError):
            self.report(
                "UNKNOWN",
                name,
                "retained metadata unavailable or invalid; contents not displayed",
            )
            return ()
        found = value["version"]
        self.report(
            "PASS" if found == version else "WARN",
            name,
            f"retained package version {found}; inventory {version}",
        )
        bins = value.get("bin")
        target = bins.get(name) if isinstance(bins, dict) else bins
        if not isinstance(target, str) or not target:
            self.report("FAIL", name, "retained package command mapping missing")
            return ()
        expected = (meta.parent / target).resolve()
        entry = prefix / "bin" / name
        if not expected.is_relative_to(meta.parent.resolve()):
            self.report(
                "UNKNOWN",
                name,
                "retained command target outside package; not inspected",
            )
        elif not executable(entry) or entry.resolve() != expected:
            self.report(
                "FAIL",
                name,
                "retained entry missing or does not match package mapping",
            )
        else:
            self.report(
                "PASS",
                name,
                "retained entry matches package mapping (not runtime verification)",
            )
            if found == version:
                return (entry,)
        return ()
