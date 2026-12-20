# Copyright (c) 2026 frank30941
"""Inspect shell loaders and inherited PATH entries."""

import os
import stat
from collections.abc import Callable, Mapping
from pathlib import Path

MIN_INSTALL_PARTS = 2
TOOL_SPECS = {
    "adr": ("npm:adr", "npm-adr", "adr"),
    "gitnexus": ("npm:gitnexus", "npm-gitnexus", "gitnexus"),
    "gws": (
        "npm:@googleworkspace/cli",
        "npm-googleworkspace-cli",
        "@googleworkspace/cli",
    ),
    "yarn": ("npm:corepack", "npm-corepack", "corepack"),
    "yarnpkg": ("npm:corepack", "npm-corepack", "corepack"),
    "pi": (
        "npm:@earendil-works/pi-coding-agent",
        "npm-earendil-works-pi-coding-agent",
        "@earendil-works/pi-coding-agent",
    ),
    "defuddle": ("npm:defuddle", "npm-defuddle", "defuddle"),
    "mssql": ("npm:sql-cli", "npm-sql-cli", "sql-cli"),
    "asyncapi": ("npm:@asyncapi/cli", "npm-asyncapi-cli", "@asyncapi/cli"),
    "node": ("node", "node", None),
    "npm": ("node", "node", None),
    "npx": ("node", "node", None),
    "markdownlint-cli2": (
        "npm:markdownlint-cli2",
        "npm-markdownlint-cli2",
        "markdownlint-cli2",
    ),
    "redocly": ("npm:@redocly/cli", "npm-redocly-cli", "@redocly/cli"),
    "openapi": ("npm:@redocly/cli", "npm-redocly-cli", "@redocly/cli"),
    "openwiki": ("npm:openwiki", "npm-openwiki", "openwiki"),
    "uv": ("uv", "uv", None),
    "pnpm": ("pnpm", "pnpm", "pnpm"),
    "pnpx": ("pnpm", "pnpm", "pnpm"),
}


def executable(path: Path) -> bool:
    """Return whether the path is an executable file."""
    return path.is_file() and os.access(path, os.X_OK)


def check_home_loaders(
    root: Path,
    home: Path,
    env: Mapping[str, str],
    report: Callable,
) -> None:
    """Inspect shell loader locations without sourcing user files."""
    for name in ("zshenv", "zprofile"):
        entry = home / f".{name}"
        expected = f'source "$HOME/.dotfiles/shell/{name}"\n'.encode()
        try:
            if env.get("ZDOTDIR") and Path(env["ZDOTDIR"]).resolve() != home.resolve():
                report(
                    "UNKNOWN",
                    entry.name,
                    "ZDOTDIR selects another directory; not inspected",
                )
                continue
            info = entry.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_size != len(expected):
                report(
                    "UNKNOWN",
                    entry.name,
                    "not the documented one-line loader; contents not inspected",
                )
                continue
            with entry.open("rb") as stream:
                matches = stream.read(len(expected) + 1) == expected
            if (
                not matches
                or (home / ".dotfiles/shell" / name).resolve(strict=True)
                != root / "shell" / name
            ):
                report(
                    "UNKNOWN",
                    entry.name,
                    "documented loader to this checkout could not be confirmed",
                )
            elif not (root / "shell" / name).is_file() or not os.access(
                root / "shell" / name,
                os.R_OK,
            ):
                report("FAIL", entry.name, "repo target is not a readable file")
            else:
                report(
                    "PASS",
                    entry.name,
                    "documented loader points to this repo (not executed)",
                )
        except FileNotFoundError:
            report("FAIL", entry.name, "required loader or repo target missing")
        except (OSError, RuntimeError):
            report("UNKNOWN", entry.name, "loader could not be inspected")


def scan_commands(
    directory: Path,
    index: int,
    commands: dict,
    report: Callable,
) -> None:
    """Count executable entries without reporting arbitrary filenames."""
    label = f"PATH[{index}]"
    dangling = unknown = 0
    try:
        with os.scandir(directory) as entries:
            for entry in entries:
                try:
                    info = entry.stat()
                    if stat.S_ISREG(info.st_mode) and os.access(entry.path, os.X_OK):
                        commands.setdefault(entry.name, []).append(index)
                except FileNotFoundError:
                    if entry.is_symlink():
                        dangling += 1
                    else:
                        unknown += 1
                except OSError:
                    unknown += 1
    except OSError:
        report("UNKNOWN", label, "directory scan incomplete")
    if dangling:
        report("WARN", label, f"dangling links={dangling}")
    if unknown:
        report("UNKNOWN", label, f"entries with unavailable metadata={unknown}")


def _check_mise_dir(
    directory: Path,
    installs: Path,
    tools: dict,
    keys: dict,
    warn: Callable,
) -> int:
    if not directory.is_relative_to(installs):
        return 0
    parts = directory.relative_to(installs).parts
    if len(parts) < MIN_INSTALL_PARTS or ".." in parts:
        return 0
    storage, version = parts[:2]
    key = keys.get(storage, storage)
    if key in tools:
        values = tools[key]
        values = values if isinstance(values, list) else [values]
        versions = [v.get("version") if isinstance(v, dict) else v for v in values]
        if version not in versions:
            warn(
                f"{key} differs from global mise declaration; check project overrides",
            )
    return 1


def _emit_commands(commands: dict, emit: Callable) -> None:
    emit(
        "PATH commands (observed): "
        f"executable_entries={sum(map(len, commands.values()))} "
        f"names={len(commands)} "
        f"multiple_entries={sum(len(v) > 1 for v in commands.values())}",
    )
    tracked = (
        "uv",
        "pnpm",
        "uvx",
        "pnpx",
        "node",
        "npm",
        "npx",
        "corepack",
        "yarn",
        "mise",
        "brew",
        "nix",
        "python3",
        "ruff",
        "pip3",
        "git",
        "rg",
        "omlx",
        "go",
        "bazel",
        "bazelisk",
        "kubectl",
        "asyncapi",
        "mssql",
    )
    positions = [
        name + "=" + ",".join(map(str, commands[name]))
        for name in tracked
        if name in commands
    ]
    for start in range(0, len(positions), 6):
        emit("PATH positions (1-based): " + " ".join(positions[start : start + 6]))
    emit(
        "PATH inventory counts each absolute directory "
        "once. Multiple entries may be wrappers or shims.",
    )


def _path_entries(env: Mapping, report: Callable) -> list[str]:
    """Distinguish an unset PATH from an empty component."""
    if "PATH" not in env:
        report("WARN", "PATH", "unset")
        return []
    return env["PATH"].split(os.pathsep)


def check_path_health(
    env: Mapping,
    installs: Path,
    report: Callable,
    tools: dict,
    emit: Callable,
) -> None:
    """Report conflicting tool providers in the inherited search path."""
    keys = {storage: key for key, storage, _ in TOOL_SPECS.values()}
    directories = _path_entries(env, report)
    seen, commands = {}, {}
    duplicates = missing = mise_dirs = 0
    for index, raw in enumerate(directories, 1):
        label = f"PATH[{index}]"
        directory = Path(raw)
        if not raw or not directory.is_absolute():
            kind = "relative" if raw else "empty"
            report(
                "WARN",
                label,
                f"{kind} component depends on working directory; inventory skipped",
            )
            continue
        try:
            info = directory.stat()
        except FileNotFoundError:
            missing += 1
            report("WARN", label, "missing directory")
            continue
        except NotADirectoryError:
            report("WARN", label, "not a directory")
            continue
        except OSError:
            report("UNKNOWN", label, "directory metadata unavailable")
            continue
        if not stat.S_ISDIR(info.st_mode):
            report("WARN", label, "not a directory")
            continue
        identity = (info.st_dev, info.st_ino)
        if identity in seen:
            duplicates += 1
            report("WARN", label, f"same directory as PATH[{seen[identity]}]")
            continue
        seen[identity] = index
        if info.st_mode & stat.S_IWOTH:
            report("WARN", label, "world-writable directory mode")
        if not os.access(directory, os.X_OK):
            report("UNKNOWN", label, "directory not searchable")
            continue
        mise_dirs += _check_mise_dir(
            directory,
            installs,
            tools,
            keys,
            lambda detail, name=label: report("WARN", name, detail),
        )
        scan_commands(directory, index, commands, report)

    emit(
        f"PATH inventory: entries={len(directories)} "
        f"unique_dirs={len(seen)} duplicates={duplicates} "
        f"missing={missing} mise_dirs={mise_dirs}",
    )
    _emit_commands(commands, emit)
