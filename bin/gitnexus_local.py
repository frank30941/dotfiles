"""Read the host and repository restrictions for an isolated GitNexus checkout."""
import json
import os
from pathlib import Path
import re
import stat
from typing import NamedTuple
from zoneinfo import ZoneInfo


def _read_private(name):
    directory = Path.home() / ".config/dotfiles-local-tools"
    info = directory.stat()
    if (directory.resolve() != directory or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700):
        raise ValueError("Unsafe GitNexus configuration directory")
    fd = os.open(directory / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd) as source:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 65536):
            raise ValueError("Unsafe GitNexus configuration file")
        return json.load(source)


class Runtime(NamedTuple):
    storage: str
    timezone: ZoneInfo
    start_hour: int
    end_hour: int

    def allows(self, now):
        return now.weekday() < 5 and self.start_hour <= now.hour < self.end_hour


def load_runtime():
    settings = _read_private("gitnexus-runtime.json")
    storage = settings["storage"]
    start, end = settings["start_hour"], settings["end_hour"]
    if not isinstance(storage, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", storage):
        raise ValueError("Invalid GitNexus storage directory name")
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= 24:
        raise ValueError("Invalid GitNexus execution window")
    return Runtime(storage, ZoneInfo(settings["timezone"]), start, end)


def load_settings(entry):
    settings = _read_private("gitnexus.json")
    alias = settings["alias"]
    remote = settings["remote"]
    host = settings["hostnames"][entry]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", alias):
        raise ValueError("Invalid GitNexus checkout alias")
    if not all(isinstance(s, str) and s and s.isprintable() for s in (remote, host)):
        raise ValueError("Invalid GitNexus repository or host restriction")
    return alias, remote, host
