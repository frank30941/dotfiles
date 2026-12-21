# Copyright (c) 2026 frank30941
"""Read Git scan inputs offline without following worktree links."""

import os
import re
import runpy
import subprocess
import sys
import tempfile
from collections import defaultdict
from collections.abc import Callable, Iterator
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
check_output = runpy.run_path(str(ROOT / "lib/checked_process.py"))["check_output"]
MODES = ("staged", "current", "history")


def git(*args: str | Path, data: bytes | None = None) -> bytes:
    """Run Git and return its captured output."""
    env = {
        "HOME": "/var/empty",
        "PATH": "/usr/bin:/bin",
        "TMPDIR": tempfile.gettempdir(),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_NO_REPLACE_OBJECTS": "1",
        "GIT_NO_LAZY_FETCH": "1",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_TERMINAL_PROMPT": "0",
        "LC_ALL": "C",
    }
    if "GIT_INDEX_FILE" in os.environ:
        env["GIT_INDEX_FILE"] = str(
            Path(os.path.normpath(os.environ["GIT_INDEX_FILE"])).absolute(),
        )
    return check_output(
        ["/usr/bin/git", *args],
        cwd=ROOT,
        env=env,
        input=data,
        stderr=subprocess.PIPE,
    )


def index() -> dict:
    """Map indexed paths to their staged blob identifiers."""
    entries = {}
    for row in git("ls-files", "--stage", "-z").split(b"\0"):
        if row:
            meta, path = row.split(b"\t", 1)
            mode, oid, stage = meta.split()
            if stage != b"0" or mode == b"160000":
                raise ValueError
            entries[path] = oid
    return entries


def staged(skip: Callable | None = None) -> Iterator[tuple[str, bytes | None]]:
    """Yield changed paths and their staged contents."""
    changed = git(
        "diff",
        "--cached",
        "--no-ext-diff",
        "--no-textconv",
        "--no-renames",
        "--name-only",
        "--diff-filter=ACMT",
        "-z",
    )
    entries = index()
    for path in changed.split(b"\0"):
        if path:
            name = os.fsdecode(path)
            yield (
                name,
                None
                if skip and skip(name)
                else read_object(git, entries[path], b"blob"),
            )


def current(skip: Callable | None = None) -> Iterator[tuple[str, bytes | None]]:
    """Yield current worktree inputs without following symlinks."""
    tracked = index()
    names = set(tracked) | set(
        git("ls-files", "--others", "--exclude-standard", "-z").split(b"\0"),
    )
    for raw in sorted(names - {b""}):
        path = ROOT / os.fsdecode(raw)
        if path.parent.resolve() != path.parent:
            raise ValueError
        if skip and skip(os.fsdecode(raw)):
            yield os.fsdecode(raw), None
        elif path.is_symlink():
            # Preserve the exact target bytes, including redundant separators.
            parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                target = os.readlink(os.fsencode(path.name), dir_fd=parent)
            finally:
                os.close(parent)
            yield os.fsdecode(raw), target
        elif path.is_file():
            yield os.fsdecode(raw), path.read_bytes()
        elif raw not in tracked or path.exists():
            raise ValueError


class GitObjectError(ValueError):
    """A Git object request or response violates the expected batch protocol."""


def _batch(git_query: Callable, keys: list[bytes]) -> Iterator[tuple[bytes, bytes]]:
    if any(not re.fullmatch(rb"[0-9a-f]{40}(?:[0-9a-f]{24})?", k) for k in keys):
        raise GitObjectError
    request = b"".join(k + b"\n" for k in keys)
    stream = BytesIO(git_query("cat-file", "--batch", data=request))
    for oid in keys:
        header = re.fullmatch(
            rb"([0-9a-f]+) (blob|tag|commit) ([0-9]{1,20})\n",
            stream.readline(),
        )
        if not header or header[1] != oid:
            raise GitObjectError
        length = int(header[3])
        if length >= stream.getbuffer().nbytes - stream.tell():
            raise GitObjectError
        content = stream.read(length)
        if stream.read(1) != b"\n":
            raise GitObjectError
        yield header[2], content
    if stream.read(1):
        raise GitObjectError


def read_object(git_query: Callable, oid: bytes, expected: bytes) -> bytes:
    """Read a typed object, peeling annotated tags as git cat-file <type> does."""
    if expected not in (b"blob", b"commit", b"tag"):
        raise GitObjectError
    seen = set()
    while oid not in seen:
        seen.add(oid)
        ((kind, content),) = _batch(git_query, [oid])
        if kind == expected:
            return content
        if kind != b"tag" or not content.startswith(b"object "):
            raise GitObjectError
        oid = content.partition(b"\n")[0].removeprefix(b"object ")
    raise GitObjectError


def _read_objects(
    paths: dict,
    commits: tuple[bytes, ...],
) -> Iterator[tuple[str, bytes, bool]]:
    keys = [*paths, *commits]
    for oid, (kind, content) in zip(keys, _batch(git, keys), strict=True):
        if kind == b"commit":
            yield "commit:" + oid[:12].decode(), content, True
        else:
            for path in sorted(paths[oid]):
                yield path, content, False


def history_revisions() -> tuple[tuple[bytes, ...], tuple[bytes, ...]]:
    """Resolve commit IDs and direct tree refs once for a history scan."""
    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        raise ValueError
    commits = tuple(git("rev-list", "--all").splitlines())
    trees = tuple(
        line.split()[1]
        for line in git(
            "for-each-ref",
            "--format=%(objecttype) %(objectname)",
        ).splitlines()
        if line.startswith(b"tree ")
    )
    return commits, trees


def tree_entries(rev: bytes) -> Iterator[tuple[str, tuple[bytes, bytes]]]:
    """Yield each path and its Git mode and blob ID without following links."""
    for row in git("ls-tree", "-rz", rev).split(b"\0"):
        if row:
            meta, path = row.split(b"\t", 1)
            mode, kind, oid = meta.split()
            if kind != b"blob":
                raise ValueError
            yield os.fsdecode(path), (mode, oid)


def history_records(
    skip: Callable | None = None,
    *,
    revisions: tuple[tuple[bytes, ...], tuple[bytes, ...]] | None = None,
) -> Iterator[tuple[str, bytes | None, bool]]:
    """Yield historical objects and distinguish metadata from file data."""
    commits, trees = revisions if revisions is not None else history_revisions()
    paths = defaultdict(set)
    for rev in commits + trees:
        for name, (_, oid) in tree_entries(rev):
            if skip and skip(name):
                yield name, None, False
            else:
                paths[oid].add(name)
    sys.stdout.write(
        f"history: {len(commits)} commits, {len(trees)} "
        f"tree refs, {len(paths)} distinct blobs"
        "\n",
    )
    yield from _read_objects(paths, commits)
