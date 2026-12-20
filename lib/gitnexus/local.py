# Copyright (c) 2026 frank30941
"""Read the host and repository restrictions for an isolated GitNexus checkout."""

import json
import os
import re
import stat
from datetime import datetime
from pathlib import Path
from typing import NamedTuple
from zoneinfo import ZoneInfo

PRIVATE_DIRECTORY_MODE = 0o700
PRIVATE_FILE_MODE = 0o600
MAX_CONFIG_BYTES = 65536
WEEKDAYS = 5
HOURS_PER_DAY = 24


def _read_private(name: str) -> dict:
    directory = Path.home() / ".config/dotfiles-local-tools"
    info = directory.stat()
    if (
        directory.resolve() != directory
        or not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) != PRIVATE_DIRECTORY_MODE
    ):
        msg = "Unsafe GitNexus configuration directory"
        raise ValueError(msg)
    fd = os.open(directory / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd) as source:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != PRIVATE_FILE_MODE
            or info.st_size > MAX_CONFIG_BYTES
        ):
            msg = "Unsafe GitNexus configuration file"
            raise ValueError(msg)
        return json.load(source)


class Runtime(NamedTuple):
    """Local storage and execution window for the index updater."""

    storage: str
    timezone: ZoneInfo
    start_hour: int
    end_hour: int

    def allows(self, now: datetime) -> bool:
        """Check the weekday and hour against the configured window."""
        return now.weekday() < WEEKDAYS and self.start_hour <= now.hour < self.end_hour


def load_runtime() -> Runtime:
    """Validate the storage name, timezone and execution window."""
    settings = _read_private("gitnexus-runtime.json")
    storage = settings["storage"]
    start, end = settings["start_hour"], settings["end_hour"]
    if not isinstance(storage, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_.-]*",
        storage,
    ):
        msg = "Invalid GitNexus storage directory name"
        raise ValueError(msg)
    if (
        type(start) is not int
        or type(end) is not int
        or not 0 <= start < end <= HOURS_PER_DAY
    ):
        msg = "Invalid GitNexus execution window"
        raise ValueError(msg)
    return Runtime(storage, ZoneInfo(settings["timezone"]), start, end)


def load_settings(entry: str) -> tuple[str, str, str]:
    """Resolve the repository alias, remote and allowed host."""
    settings = _read_private("gitnexus.json")
    alias = settings["alias"]
    remote = settings["remote"]
    host = settings["hostnames"][entry]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", alias):
        msg = "Invalid GitNexus checkout alias"
        raise ValueError(msg)
    if not all(isinstance(s, str) and s and s.isprintable() for s in (remote, host)):
        msg = "Invalid GitNexus repository or host restriction"
        raise ValueError(msg)
    return alias, remote, host
