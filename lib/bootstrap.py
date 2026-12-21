# Copyright (c) 2026 frank30941
"""Inspect and create only the two standard shell loaders."""

import os
import runpy
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path

LIB = Path(__file__).resolve().parent
loaders = runpy.run_path(str(LIB / "shell_loaders.py"))
LOADERS = loaders["LOADERS"]
SOURCES = (
    *LOADERS,
    "startup-path.zsh",
    "managed-path.zsh",
    "mise-path.zsh",
    "context.zsh",
)


def _syntax_command(argv: list[str], _options: dict) -> None:
    if argv != ["/bin/zsh", "-fn"]:
        msg = "Only non-executing Zsh syntax checks are supported"
        raise ValueError(msg)


syntax = runpy.run_path(str(LIB / "checked_process.py"))["ProcessRunner"](
    _syntax_command,
)


def _ready(root: Path, home: Path) -> bool:
    if not loaders["uses_home"](home, os.environ):
        sys.stderr.write("FAIL: ZDOTDIR must select HOME\n")
        return False
    shell = root / "shell"
    if (home / ".dotfiles").resolve(strict=True) != root or shell.is_symlink():
        sys.stderr.write("FAIL: expected this checkout at ~/.dotfiles\n")
        return False
    for name in SOURCES:
        path = shell / name
        if path.is_symlink() or not path.is_file() or not path.stat().st_size:
            sys.stderr.write(f"FAIL: expected readable shell/{name}\n")
            return False
        result = syntax.run_process(
            ["/bin/zsh", "-fn"],
            input=path.read_bytes(),
            env={"PATH": "/usr/bin:/bin", "HOME": "/var/empty"},
            capture_output=True,
            timeout=5,
        )
        if result.returncode:
            sys.stderr.write(f"FAIL: invalid Zsh syntax in shell/{name}\n")
            return False
    return True


def _publish(entry: Path, data: bytes) -> None:
    # A hard link publishes the complete file only if the target is still absent.
    with ExitStack() as cleanup:
        with tempfile.NamedTemporaryFile(
            dir=entry.parent,
            prefix=".dotfiles-loader-",
            delete=False,
        ) as stream:
            temporary = Path(stream.name)
            cleanup.callback(temporary.unlink, missing_ok=True)
            # Restore owner access masked by the caller without changing its umask.
            os.fchmod(stream.fileno(), 0o600)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, entry)


def _inspect(home: Path, entries: dict[Path, bytes], mode: str) -> list[Path] | None:
    states = {p: loaders["loader_state"](p, data) for p, data in entries.items()}
    missing = [path for path, state in states.items() if state == "MISSING"]
    blocked = "CONFLICT" in states.values()
    if missing and mode != "verify" and not os.access(home, os.W_OK | os.X_OK):
        sys.stderr.write("FAIL: cannot create shell loaders in HOME\n")
        blocked = True
    for path, state in states.items():
        label = state
        if mode == "--plan" and state == "MISSING":
            label = "BLOCKED" if blocked else "CREATE"
        sys.stdout.write(f"{label} {path.name}\n")
    return None if blocked else missing


def bootstrap(root: Path, home: Path, mode: str) -> int:
    """Reject conflicts before writing, then verify all created loaders."""
    try:
        if not _ready(root, home):
            return 1
        entries = {home / f".{name}": data for name, data in LOADERS.items()}
        missing = _inspect(home, entries, mode)
        if missing is None:
            return 1
        if mode == "--apply":
            for entry in missing:
                _publish(entry, entries[entry])
            return int(_inspect(home, entries, "verify") != [])
    except (OSError, RuntimeError, subprocess.TimeoutExpired):
        sys.stderr.write("FAIL: inspect checkout and loaders before retrying\n")
        return 1
    return int(mode == "verify" and bool(missing))
