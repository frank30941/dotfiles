# Copyright (c) 2026 frank30941
"""Share the shell loader contract between bootstrap and diagnostics."""

import os
import stat
from collections.abc import Mapping
from pathlib import Path

LOADERS = {
    name: f'source "$HOME/.dotfiles/shell/{name}"\n'.encode()
    for name in ("zshenv", "zprofile")
}


def uses_home(home: Path, env: Mapping[str, str]) -> bool:
    """Accept the default location or an absolute ZDOTDIR resolving to HOME."""
    if "ZDOTDIR" not in env:
        return True
    directory = Path(env["ZDOTDIR"])
    try:
        if not directory.is_absolute() or not directory.is_dir():
            return False
        return directory.resolve(strict=True) == home.resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return False


def loader_state(entry: Path, expected: bytes) -> str:
    """Compare only regular files of the expected size without following links."""
    try:
        info = entry.lstat()
    except FileNotFoundError:
        return "MISSING"
    if not stat.S_ISREG(info.st_mode) or info.st_size != len(expected):
        return "CONFLICT"
    with os.fdopen(
        os.open(entry, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK),
        "rb",
    ) as stream:
        if stream.read(len(expected) + 1) != expected:
            return "CONFLICT"
    return "PASS"
