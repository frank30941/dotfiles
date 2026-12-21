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
    commits: list[bytes],
    snapshots: list[dict] | None,
) -> Iterator[tuple[str, bytes, bool]]:
    blobs = {}
    keys = [*paths, *commits]
    for oid, (kind, content) in zip(keys, _batch(git, keys), strict=True):
        if kind == b"commit":
            yield "commit:" + oid[:12].decode(), content, True
        else:
            if snapshots is not None:
                blobs[oid] = content
            for path in sorted(paths[oid]):
                yield path, content, False

    # Share the scanned bytes across snapshots instead of reading blobs again.
    for tree in snapshots or ():
        for path, (mode, oid) in tree.items():
            tree[path] = (mode.startswith(b"100"), blobs[oid])


def history_records(
    skip: Callable | None = None,
    *,
    snapshots: list[dict] | None = None,
) -> Iterator[tuple[str, bytes | None, bool]]:
    """Yield historical records, then fill optional trees with (regular, content)."""
    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        raise ValueError
    commits = git("rev-list", "--all").splitlines()
    paths = defaultdict(set)
    # Include direct tree refs (e.g. local snapshots) and all paths for shared blobs.
    trees = [
        line.split()[1]
        for line in git(
            "for-each-ref",
            "--format=%(objecttype) %(objectname)",
        ).splitlines()
        if line.startswith(b"tree ")
    ]
    for rev in commits + trees:
        snapshot = {}
        for row in git("ls-tree", "-rz", rev).split(b"\0"):
            if row:
                meta, path = row.split(b"\t", 1)
                mode, kind, oid = meta.split()
                if kind != b"blob":
                    raise ValueError
                name = os.fsdecode(path)
                if skip and skip(name):
                    yield name, None, False
                else:
                    paths[oid].add(name)
                    if snapshots is not None:
                        snapshot[name] = (mode, oid)
        if snapshots is not None:
            snapshots.append(snapshot)
    sys.stdout.write(
        f"history: {len(commits)} commits, {len(trees)} "
        f"tree refs, {len(paths)} distinct blobs"
        "\n",
    )
    yield from _read_objects(paths, commits, snapshots)
