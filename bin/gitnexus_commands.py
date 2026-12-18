# Copyright (c) 2026 frank30941
"""Allow only the argument vectors required by the isolated GitNexus updaters."""

import re
from pathlib import Path

GIT_PREFIX = (
    "/usr/bin/git",
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "filter.lfs.process=",
    "-c",
    "filter.lfs.smudge=",
    "-c",
    "filter.lfs.clean=",
    "-c",
    "filter.lfs.required=false",
)
_GIT_COMMANDS = {
    ("remote", "get-url", "origin"),
    ("rev-parse", "--abbrev-ref", "HEAD"),
    ("rev-parse", "HEAD"),
    ("rev-parse", "refs/remotes/origin/main"),
    ("status", "--porcelain=v1"),
    ("ls-remote", "--exit-code", "origin", "refs/heads/main"),
    (
        "fetch",
        "--depth=1",
        "--no-tags",
        "--no-recurse-submodules",
        "origin",
        "+refs/heads/main:refs/remotes/origin/main",
    ),
}
COUNT_QUERY = "MATCH (n:File) RETURN count(n) AS maintenance_file_count"
INDEX_QUERY = "CALL SHOW_INDEXES() RETURN table_name,index_name,extension_loaded"
SCORE_QUERY = (
    "CALL QUERY_FTS_INDEX('File','file_fts','bazel') "
    "RETURN node.name AS name,score ORDER BY score DESC LIMIT 10"
)
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
VERSION = "1.6.12"
NEXUS_PATH = (
    f".local/share/mise/installs/npm-gitnexus/{VERSION}/node_modules/.bin/gitnexus"
)


def _allowed_git(args: tuple[str, ...]) -> bool:
    match args:
        case ("checkout", "--detach", target):
            return re.fullmatch(r"[0-9a-f]{40}", target) is not None
        case ("cat-file", "-e", target):
            return re.fullmatch(r"[0-9a-f]{40}:\.gitnexusrc", target) is not None
        case _:
            return args in _GIT_COMMANDS


def _allowed_analysis(alias: str, work: str) -> bool:
    # Compare the original argument, not a normalized or resolved path.
    storage = Path(work).parent.name
    return (
        _NAME.fullmatch(alias) is not None
        and _NAME.fullmatch(storage) is not None
        and work == str(Path.home() / ".local/share" / storage / alias)
    )


def _allowed_nexus(args: tuple[str, ...], *, scheduled: bool) -> bool:
    match args:
        case ("--version",):
            return True
        case ("cypher", "-r", alias, query):
            return _NAME.fullmatch(alias) is not None and (
                query == COUNT_QUERY
                or (scheduled and query in (INDEX_QUERY, SCORE_QUERY))
            )
        case ("query", "-r", alias, "-l", "3", "bazel"):
            return scheduled and _NAME.fullmatch(alias) is not None
        case ("analyze", *flags, "--name", alias, work):
            expected = ["--index-only", "--workers", "4"]
            if scheduled:
                expected.insert(0, "--force")
            return flags == expected and _allowed_analysis(alias, work)
        case _:
            return False


def validate_command(argv: list[str], *, scheduled: bool = False) -> None:
    """Validate one updater command without loading local repository settings."""
    if isinstance(argv, list) and argv and all(type(arg) is str for arg in argv):
        command = tuple(argv)
        if command == ("/usr/sbin/scutil", "--get", "LocalHostName"):
            return
        if command[: len(GIT_PREFIX)] == GIT_PREFIX and _allowed_git(
            command[len(GIT_PREFIX) :],
        ):
            return
        if command[0] == str(Path.home() / NEXUS_PATH) and _allowed_nexus(
            command[1:],
            scheduled=scheduled,
        ):
            return
    msg = "Invalid GitNexus command"
    raise ValueError(msg)
