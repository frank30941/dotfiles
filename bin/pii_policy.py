# Copyright (c) 2026 frank30941
"""Validate public PII decisions and optional local literal identifiers."""

import hashlib
import json
import os
import re
import stat
import tomllib
from contextlib import ExitStack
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


def _require(valid: object) -> None:
    if not valid:
        msg = "Invalid PII policy"
        raise ValueError(msg)


def _read(
    base: Path,
    directories: tuple[str, ...],
    filename: str,
    *,
    private: bool,
) -> str:
    # Pin each directory while opening its child. Never follow config symlinks.
    with ExitStack() as stack:
        parent = None
        for part in (base, *directories):
            parent = os.open(
                part,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                dir_fd=parent,
            )
            stack.callback(os.close, parent)
        if private:
            # A missing file is optional for hooks. Reject unsafe entries before open.
            entry = os.stat(filename, dir_fd=parent, follow_symlinks=False)
            info = os.fstat(parent)
            _require(
                stat.S_ISREG(entry.st_mode)
                and info.st_uid == os.getuid()
                and stat.S_IMODE(info.st_mode) == PRIVATE_DIRECTORY_MODE,
            )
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
        source = _read(home, (".config", "dotfiles"), "pii-rules.json", private=True)
    except FileNotFoundError as error:
        if optional and error.filename in (".config", "dotfiles", "pii-rules.json"):
            return set()
        raise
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
    """Load public rules. None enables private rules only when present."""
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
            set() if private is False else _identifiers(home, optional=private is None)
        )
        return Policy(rules, exceptions, identifiers)
    except (OSError, ValueError, RecursionError):
        # Parser diagnostics and filesystem errors can contain private values.
        msg = "Invalid or unavailable PII policy"
        raise ValueError(msg) from None
