# Copyright (c) 2026 frank30941
"""Validate public skill registrations from a Git index or committed tree."""

import json
import os
import re
from collections.abc import Callable, Iterator
from functools import cache
from pathlib import Path
from uuid import UUID

_MANIFEST = "agent-config/local-skills.txt"
_LIBRARY = "agent-config/skills/"
_SCHEMA = ".skills-manager/schema.json"


def _skill_names(index: dict, git: Callable) -> set[str]:
    if _MANIFEST not in index:
        return set()
    mode, oid = index[_MANIFEST]
    if mode not in ("100644", "100755"):
        raise ValueError
    return parse_skill_names(git("cat-file", "blob", oid).decode())


def parse_skill_names(manifest: str) -> set[str]:
    """Validate the public manifest without enumerating the skill library."""
    names = set()
    for line in manifest.splitlines():
        name = line.partition("#")[0].strip()
        if not name:
            continue
        if name in names or not re.fullmatch("[a-z0-9]+(?:-[a-z0-9]+)*", name):
            raise ValueError
        names.add(name)
    return names


def _unique_fields(pairs: list[tuple[str, object]]) -> dict:
    # A repeated key could hide an earlier private value from the policy.
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError
    return record


def _metadata(oid: str, git: Callable) -> dict:
    data = json.loads(git("cat-file", "blob", oid), object_pairs_hook=_unique_fields)
    if not isinstance(data, dict) or type(data["schema_version"]) is not int:
        raise ValueError
    return data


def _registration(path: str, oid: str, git: Callable) -> str:
    identifier = Path(path).stem
    if path != f".skills-manager/skills/{UUID(identifier)}.json":
        raise ValueError
    record = _metadata(oid, git)
    if record["enabled"] is not True:
        raise ValueError
    name = record["path"]
    if record != {
        "schema_version": 1,
        "skill_id": identifier,
        "path": name,
        "path_key": name,
        "enabled": True,
        "tags": [],
        "source": {"type": "local", "ref": None, "subpath": None, "branch": None},
    }:
        raise ValueError
    return name


def _skill_files(index: dict) -> Iterator[tuple[str, str]]:
    for path, (mode, oid) in index.items():
        folded = path.casefold()
        if folded in {"agent-config", _LIBRARY.rstrip("/")}:
            raise ValueError
        if folded.startswith(_MANIFEST + "/") or (
            folded == _MANIFEST and path != _MANIFEST
        ):
            raise ValueError
        if not folded.startswith(_LIBRARY):
            continue
        if not path.startswith(_LIBRARY) or mode not in ("100644", "100755"):
            raise ValueError
        yield path.removeprefix(_LIBRARY), oid


def check_skills(index: dict, git: Callable) -> None:
    """Require one public registration and source directory per listed skill."""
    names = _skill_names(index, git)
    pending = names.copy()
    for relative, oid in _skill_files(index):
        name, _, item = relative.partition("/")
        if relative == _SCHEMA:
            if _metadata(oid, git) != {
                "schema_version": 1,
                "app_min_version": "2.0.0",
                "created_by": "skills-manager",
            }:
                raise ValueError
        elif name == ".skills-manager":
            pending.remove(_registration(relative, oid, git))
        elif (
            name not in names
            or not item
            or re.search(
                r"(^|/)\.skills-manager(/|$)|\.(db|sqlite3?)(-|$)",
                item,
                re.IGNORECASE,
            )
        ):
            raise ValueError
    if pending or (names and _LIBRARY + _SCHEMA not in index):
        raise ValueError
    if any(f"{_LIBRARY}{name}/SKILL.md" not in index for name in names):
        raise ValueError


def revision_checker(git: Callable) -> Callable:
    """Share snapshots between adjacent commits within a single push."""

    @cache
    def snapshot(rev: bytes) -> dict:
        entries = {}
        rows = git("ls-tree", "-rz", rev).split(b"\0")
        if rows.pop():
            raise ValueError
        for row in rows:
            meta, raw = row.split(b"\t", 1)
            name = os.fsdecode(raw)
            folded = name.casefold()
            if folded in {
                "agent-config",
                _LIBRARY.rstrip("/"),
                _MANIFEST,
            } or folded.startswith((_LIBRARY, _MANIFEST + "/")):
                mode, _, oid = meta.decode("ascii").split()
                entries[name] = (mode, oid)
        return entries

    def check(rev: bytes, parent: bytes | None) -> None:
        current = snapshot(rev)
        previous = snapshot(parent) if parent else {}
        if current == previous:
            return
        # Old manifests listed local skills before any library was committed.
        if current.keys() | previous.keys() == {_MANIFEST}:
            _skill_names(current, git)
        else:
            check_skills(current, git)

    return check
