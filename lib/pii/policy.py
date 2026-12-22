# Copyright (c) 2026 frank30941
"""Validate public PII decisions and optional local literal identifiers."""

import hashlib
import json
import os
import re
import secrets
import stat
import tomllib
from contextlib import ExitStack, suppress
from pathlib import Path

PRIVATE_DIRECTORY_MODE = 0o700
PRIVATE_FILE_MODE = 0o600

PRIVATE_RULES = {
    "accounts": "PII-003",
    "names": "PII-003",
    "emails": "PII-003",
    "organizations": "PII-004",
    "domains": "PII-006",
    "hosts": "PII-006",
}
EXCEPTABLE = {"PII-001", "PII-002", "PII-005", "PII-007"}
REQUIRED = EXCEPTABLE | set(PRIVATE_RULES.values()) | {"PII-009"}
LIMIT = 65536
RULES = "pii-rules.json"
LOCAL = (".config", "dotfiles")
BACKUPS = ".dotfiles-pii-backups"
MARKER = ".dotfiles-pii-required"


def _require(valid: object) -> None:
    if not valid:
        msg = "Invalid PII policy"
        raise ValueError(msg)


def _directory(
    stack: ExitStack,
    home: Path,
    parts: tuple[str, ...],
    *,
    create: bool = False,
) -> int:
    """Pin each directory without following links or changing existing modes."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    parent = os.open(home, flags)
    stack.callback(os.close, parent)
    for part in parts:
        if create:
            with suppress(FileExistsError):
                os.mkdir(part, PRIVATE_DIRECTORY_MODE, dir_fd=parent)
        parent = os.open(part, flags, dir_fd=parent)
        stack.callback(os.close, parent)
        if part == BACKUPS or (create and part != ".config"):
            _check_directory(os.fstat(parent))
    return parent


def _check_directory(info: os.stat_result) -> None:
    _require(
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == os.getuid()
        and stat.S_IMODE(info.st_mode) == PRIVATE_DIRECTORY_MODE,
    )


def _read(
    base: Path,
    directories: tuple[str, ...],
    filename: str,
    *,
    private: bool,
) -> str:
    # Pin each directory while opening its child. Never follow config symlinks.
    with ExitStack() as stack:
        parent = _directory(stack, base, directories)
        if private:
            # A missing file is optional for hooks. Reject unsafe entries before open.
            entry = os.stat(filename, dir_fd=parent, follow_symlinks=False)
            _check_directory(os.fstat(parent))
            _require(stat.S_ISREG(entry.st_mode))
        try:
            fd = os.open(
                filename,
                os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                dir_fd=parent,
            )
        except FileNotFoundError as error:
            # A file observed above cannot disappear and silently disable checks.
            raise ValueError from error
        stack.callback(os.close, fd)
        info = os.fstat(fd)
        _require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= LIMIT)
        if private:
            _require(
                os.path.samestat(entry, info)
                and info.st_uid == os.getuid()
                and stat.S_IMODE(info.st_mode) == PRIVATE_FILE_MODE
                and info.st_nlink == 1,
            )
        data = os.read(fd, LIMIT + 1)
        _require(len(data) == info.st_size)
        if private:
            try:
                current = os.stat(filename, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError as error:
                raise ValueError from error
            _require(
                os.path.samestat(entry, current)
                and entry.st_ctime_ns == current.st_ctime_ns
                and entry.st_mtime_ns == current.st_mtime_ns,
            )
        return data.decode("utf-8")


def _unique(pairs: list[tuple]) -> dict:
    result = dict(pairs)
    _require(len(result) == len(pairs))
    return result


def _text(value: object) -> bool:
    return (
        isinstance(value, str)
        and value
        and value == value.strip()
        and value.isprintable()
    )


def _identifiers(home: Path, *, optional: bool) -> set:
    try:
        source = _read(home, LOCAL, RULES, private=True)
    except FileNotFoundError as error:
        if optional and error.filename in (*LOCAL, RULES):
            return set()
        raise
    return _parse(source)


def _parse(source: str) -> set:
    config = json.loads(source, object_pairs_hook=_unique)
    _require(isinstance(config, dict) and config.keys() == {"version", "identifiers"})
    _require(type(config["version"]) is int and config["version"] == 1)
    groups = config["identifiers"]
    _require(
        isinstance(groups, dict) and groups and groups.keys() <= PRIVATE_RULES.keys(),
    )
    identifiers = set()
    for group, values in groups.items():
        _require(isinstance(values, list) and values)
        for value in values:
            _require(_text(value))
            identifiers.add((PRIVATE_RULES[group], value.casefold()))
    return identifiers


def _required(home: Path) -> bool:
    try:
        info = (home / MARKER).lstat()
    except FileNotFoundError:
        return False
    _check_directory(info)
    return True


def _save(home: Path, parts: tuple[str, ...], source: str) -> None:
    """Publish only complete, validated files and never replace an existing name."""
    _parse(source)
    with ExitStack() as stack:
        parent = _directory(stack, home, parts, create=True)
        temp = f".pii-{secrets.token_hex(16)}"
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        fd = os.open(temp, flags, PRIVATE_FILE_MODE, dir_fd=parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(source.encode())
                stream.flush()
                os.fsync(fd)
            os.link(
                temp,
                RULES,
                src_dir_fd=parent,
                dst_dir_fd=parent,
                follow_symlinks=False,
            )
        finally:
            os.unlink(temp, dir_fd=parent)
    _require(_read(home, parts, RULES, private=True) == source)


def _set_required(home: Path, *, current: bool, required: bool) -> None:
    if required != current:
        marker = home / MARKER
        if required:
            marker.mkdir(mode=PRIVATE_DIRECTORY_MODE)
        else:
            marker.rmdir()
    _require(_required(home) == required)


def manage_rules(home: Path, args: list[str], data: bytes = b"") -> str:
    """Manage only the caller's fixed local paths, never returning identifiers."""
    _require(home.is_absolute() and stat.S_ISDIR(home.lstat().st_mode))
    current = _required(home)
    match args:
        case ["status"]:
            return "hooks=required" if current else "hooks=optional"
        case ["init"]:
            _require(0 < len(data) <= LIMIT)
            _save(home, LOCAL, data.decode())
        case ["check"]:
            _identifiers(home, optional=False)
        case ["backup"]:
            source = _read(home, LOCAL, RULES, private=True)
            key = secrets.token_hex(16)
            _save(home, (BACKUPS, key), source)
            return f"backup={key}"
        case ["restore" | "check" as action, key] if re.fullmatch("[a-f0-9]{32}", key):
            source = _read(home, (BACKUPS, key), RULES, private=True)
            if action == "check":
                _parse(source)
                return "OK backup"
            _save(home, LOCAL, source)
        case ["require" | "optional" as action]:
            _set_required(home, current=current, required=action == "require")
        case _:
            msg = "Unknown rules action"
            raise ValueError(msg)
    mode = "required" if _required(home) else "optional"
    return f"OK hooks={mode}"


def _exceptions(entries: list) -> set:
    _require(isinstance(entries, list))
    exceptions = set()
    for entry in entries:
        _require(
            isinstance(entry, dict)
            and entry.keys() == {"rule", "path", "sha256", "reason"},
        )
        _require(all(_text(value) for value in entry.values()))
        rule, path, digest = entry["rule"], entry["path"], entry["sha256"]
        _require(rule in EXCEPTABLE and re.fullmatch("[a-f0-9]{64}", digest))
        _require(not any(part in ("", ".", "..") for part in path.split("/")))
        _require(not set(path).intersection("\\*?[]"))
        exceptions.add((rule, path, digest))
    return exceptions


class Policy:
    """Validated privacy rules and matching inputs."""

    def __init__(self, rules: dict, exceptions: set, identifiers: set) -> None:
        """Store the validated rules, line exceptions and local identifiers."""
        self._rules = rules
        self._exceptions = exceptions
        self._identifiers = identifiers
        self.private_enabled = bool(identifiers)

    def decision(self, rule: str) -> str:
        """Look up the configured action for a rule."""
        _require(rule in self._rules)
        return self._rules[rule]

    def excepted(self, rule: str, path: str, line: bytes) -> bool:
        """Match the rule, path and exact source line digest."""
        return (rule, path, hashlib.sha256(line).hexdigest()) in self._exceptions

    def private_hits(self, data: bytes) -> set[tuple[str, int]]:
        """Return matching rules and line numbers without literal values."""
        hits = set()
        if self._identifiers:
            for number, line in enumerate(data.split(b"\n"), 1):
                text = line.decode("utf-8", errors="replace").casefold()
                for rule, literal in self._identifiers:
                    if literal in text:
                        hits.add((rule, number))
        return hits


def load_policy(root: Path, home: Path, *, private: bool | None) -> Policy:
    """Load public rules. None selects the local hook policy."""
    try:
        source = _read(root, ("config", "privacy"), "policy.toml", private=False)
        config = tomllib.loads(source)
        _require(config.keys() <= {"version", "rules", "exceptions"})
        _require(type(config.get("version")) is int and config["version"] == 1)
        rules = config.get("rules")
        _require(isinstance(rules, dict) and rules.keys() == REQUIRED)
        for rule, action in rules.items():
            _require(action == "BLOCK" or (rule == "PII-007" and action == "REVIEW"))
        exceptions = _exceptions(config.get("exceptions", []))
        identifiers = (
            set()
            if private is False
            else _identifiers(home, optional=private is None and not _required(home))
        )
        return Policy(rules, exceptions, identifiers)
    except (OSError, ValueError, RecursionError):
        # Parser diagnostics and filesystem errors can contain private values.
        msg = "Invalid or unavailable PII policy"
        raise ValueError(msg) from None
