# Copyright (c) 2026 Dotfiles contributors
"""Inspect the pinned uv tool without running its interpreter or commands."""

import re
import shutil
import tomllib
from collections.abc import Callable, Mapping
from email.parser import Parser
from pathlib import Path

from lib.doctor.paths import executable
from lib.uv_tools import COMMANDS, load_manifest


def _read(path: Path) -> str:
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError
    return path.read_text(encoding="utf-8")


def _check_python(tool: Path, python: str, minor: str) -> None:
    runtime = tool.parent.parent / "python" / f"cpython-{python}-macos-aarch64-none"
    expected = runtime / "bin" / minor
    actual = tool / "bin/python"
    config = _read(tool / "pyvenv.cfg").splitlines()
    versions = []
    for line in config:
        key, _, value = line.partition("=")
        if key.strip() == "version_info":
            versions.append(value.strip())
    resolved = expected.resolve(strict=True)
    if (
        versions != [python]
        or not resolved.is_relative_to(runtime)
        or actual.resolve(strict=True) != resolved
        or not executable(actual)
    ):
        raise ValueError


def _receipt_issue(
    tool: Path,
    entries: Path,
    python: str,
    packages: dict[str, str],
) -> str | None:
    data = tomllib.loads(_read(tool / "uv-receipt.toml"))["tool"]
    requirements = [(r["name"], r["specifier"]) for r in data["requirements"]]
    commands = [(e["name"], e["install-path"], e["from"]) for e in data["entrypoints"]]
    if data["python"] != python:
        return f"expected Python {python}"
    if len(requirements) != len(packages) or len(commands) != len(COMMANDS):
        return "unexpected package or command count"
    for name, pin in packages.items():
        if (name, "==" + pin) not in requirements:
            return f"expected {name}=={pin}"
    for name, source in COMMANDS.items():
        if (name, str(entries / name), source) not in commands:
            return f"expected {name} from {source} in the user bin directory"
    return None


def _check_packages(site: Path, packages: dict[str, str], report: Callable) -> None:
    if site.resolve(strict=True) != site:
        raise ValueError
    installed = []
    for directory in site.glob("*.dist-info"):
        metadata = Parser().parsestr(_read(directory / "METADATA"), headersonly=True)
        (name,) = metadata.get_all("Name", [])
        (version,) = metadata.get_all("Version", [])
        installed.append((re.sub(r"[-_.]+", "-", name.lower()), version))
    if sorted(installed) == sorted(packages.items()):
        report("PASS", "uv PyInstaller packages", "all installed versions match")
        return
    if len(installed) != len(packages):
        report("FAIL", "uv PyInstaller packages", "unexpected distribution count")
    for name, pin in packages.items():
        if installed.count((name, pin)) != 1:
            report("FAIL", f"uv PyInstaller {name}", f"expected METADATA version {pin}")


def _check_entries(tool: Path, entries: Path, path: str, report: Callable) -> None:
    matched = True
    for name in COMMANDS:
        entry = entries / name
        target = tool / "bin" / name
        label = f"uv PyInstaller {name}"
        if not entry.is_symlink() or entry.resolve() != target or not executable(entry):
            matched = False
            report("FAIL", label, "missing, redirected or non-executable entry")
        elif shutil.which(name, path=path) != str(entry):
            matched = False
            report("WARN", label, "inherited PATH does not select the uv entry")
    if matched:
        report("PASS", "uv PyInstaller entries", "links and PATH match the tool")


def check_pyinstaller(
    root: Path,
    home: Path,
    env: Mapping[str, str],
    report: Callable,
) -> None:
    """Compare the optional Apple Silicon installation with its declaration."""
    stage = "declaration"
    try:
        python, packages = load_manifest(root)
        minor = "python" + python.rsplit(".", 1)[0]
        stage = "installation"
        local = home.resolve() / ".local"
        entries = local / "bin"
        tool = local / "share/uv/tools/pyinstaller"
        if tool.resolve() != tool or entries.resolve() != entries:
            report("FAIL", "uv PyInstaller", "installation directory redirected")
            return
        if not tool.exists() and not any(
            entry.exists() or entry.is_symlink()
            for entry in (entries / name for name in COMMANDS)
        ):
            report("WARN", "uv PyInstaller", "optional tool not installed")
            return
        stage = "Python"
        _check_python(tool, python, minor)
        stage = "receipt"
        issue = _receipt_issue(tool, entries, python, packages)
        if issue:
            report("FAIL", "uv PyInstaller receipt", issue)
        else:
            report("PASS", "uv PyInstaller", f"Python {python} and uv receipt match")
        stage = "packages"
        _check_packages(tool / "lib" / minor / "site-packages", packages, report)
        stage = "entries"
        _check_entries(tool, entries, env.get("PATH", ""), report)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, AttributeError):
        report("FAIL", f"uv PyInstaller {stage}", "missing, redirected or invalid")
