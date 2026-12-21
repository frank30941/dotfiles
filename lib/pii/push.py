# Copyright (c) 2026 frank30941
"""Collect outgoing Git objects from pre-push input without contacting a remote."""

import os
import re
import runpy
import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path


def _valid_ref(name: bytes) -> bool:
    """Check fully qualified push refs byte-for-byte without launching Git."""
    return (
        name.startswith(b"refs/")
        and not name.endswith(b".")
        and b".." not in name
        and b"@{" not in name
        and not re.search(rb"[\x00-\x20\x7f~^:?*\[\\]", name)
        and all(
            part and not part.startswith(b".") and not part.endswith(b".lock")
            for part in name.split(b"/")
        )
    )


def _object_type(git: Callable, key: bytes) -> bytes:
    # Each caller has checked the full ID against the repository's hash format.
    return git("cat-file", "--batch-check=%(objecttype)", data=key + b"\n").strip()


def _known_base(git: Callable, base: bytes, zero: bytes) -> bytes:
    if base != zero:
        # An unknown remote tip is normal after someone else has pushed.
        kind = _object_type(git, base)
        if kind == base + b" missing":
            base = zero
        elif kind not in (b"commit", b"tag"):
            raise ValueError
    return base


def _updates(
    git: Callable,
    updates: bytes,
    oid: re.Pattern[bytes],
    zero: bytes,
) -> Iterator[tuple[bytes, bytes, bytes | None]]:
    if not updates:
        return
    for line in updates.removesuffix(b"\n").split(b"\n"):
        local, tip, remote, base = line.split(b" ")
        if not oid.fullmatch(tip) or not oid.fullmatch(base) or not _valid_ref(remote):
            raise ValueError
        if tip == zero:
            if local != b"(delete)":
                raise ValueError
            continue
        if local not in (b"HEAD", tip) and not _valid_ref(local):
            raise ValueError
        base = _known_base(git, base, zero)
        yield remote, tip, None if base == zero else base


def _changed_files(
    git: Callable,
    commit: tuple[bytes, bytes | None],
    oid: re.Pattern[bytes],
    *,
    files: set,
) -> Iterator[tuple[str, bytes]]:
    rev, before = commit
    rows = git(
        "diff-tree",
        "--raw",
        "--no-commit-id",
        "--no-abbrev",
        "--no-renames",
        "--no-ext-diff",
        "--no-textconv",
        "--diff-filter=AMT",
        "-r",
        "-z",
        before or "--root",
        rev,
        "--",
    ).split(b"\0")
    if rows.pop() or len(rows) % 2:
        raise ValueError
    for meta, raw in zip(rows[::2], rows[1::2], strict=True):
        _, mode, _, blob, _ = meta.split()
        if mode not in (b"100644", b"100755", b"120000") or not oid.fullmatch(blob):
            raise ValueError
        path = os.fsdecode(raw)
        if (path, blob) not in files:
            files.add((path, blob))
            yield path, blob


def _skill_checker(git: Callable) -> Callable:
    helper = Path(__file__).resolve().parents[1] / "public_skills.py"
    if not helper.is_file() or helper.is_symlink():
        raise ValueError
    return runpy.run_path(str(helper))["revision_checker"](git)


def _records(
    git: Callable,
    read_object: Callable,
    skip: Callable,
    updates: bytes,
) -> Iterator[tuple[str, bytes | None, bool]]:
    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        raise ValueError
    size = {b"sha1": 40, b"sha256": 64}[
        git("rev-parse", "--show-object-format").strip()
    ]
    oid = re.compile(rb"[0-9a-f]{%d}" % size)
    commits, tags, files = set(), set(), set()
    for remote, initial_tip, base in _updates(git, updates, oid, b"0" * size):
        tip = initial_tip
        yield "ref:" + os.fsdecode(remote), remote, True
        while (kind := _object_type(git, tip)) == b"tag":
            data = read_object(git, tip, b"tag")
            if tip not in tags:
                yield "tag:" + tip.decode(), data, True
                tags.add(tip)
            target = data.partition(b"\n")[0]
            tip = target.removeprefix(b"object ")
            if target == tip or not oid.fullmatch(tip):
                raise ValueError
        if kind != b"commit":
            raise ValueError
        # Compute ranges separately. One ref's base must not exclude another's commits.
        revision = base + b"^{commit}.." + tip if base else tip
        commits.update(
            git("rev-list", "--stdin", "--", data=revision + b"\n").splitlines(),
        )

    check_skills = _skill_checker(git)
    for rev in sorted(commits):
        if not oid.fullmatch(rev):
            raise ValueError
        data = read_object(git, rev, b"commit")
        yield "commit:" + rev[:12].decode(), data, True
        # Every incoming parent is visited independently. A first-parent diff
        # covers merge resolutions without re-reading unrelated pre-existing files.
        before = _first_parent(data, oid)
        check_skills(rev, before)
        for path, blob in _changed_files(git, (rev, before), oid, files=files):
            content = None if skip(path) else read_object(git, blob, b"blob")
            yield path, content, False


def _first_parent(data: bytes, oid: re.Pattern[bytes]) -> bytes | None:
    parent = data.split(b"\n", 2)[1]
    if not parent.startswith(b"parent "):
        return None
    if not oid.fullmatch(parent[7:]):
        raise ValueError
    return parent[7:]


def push_records(
    *,
    git: Callable,
    read_object: Callable,
    skip: Callable,
    updates: bytes,
) -> Iterator[tuple[str, bytes | None, bool]]:
    """Yield outgoing objects using only locally available Git data."""
    try:
        yield from _records(git, read_object, skip, updates)
    except (ValueError, OSError, subprocess.SubprocessError, KeyError, IndexError):
        raise ValueError from None
