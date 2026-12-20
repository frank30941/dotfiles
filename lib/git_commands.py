# Copyright (c) 2026 frank30941
"""Allow only Git queries used by the dotfiles checks and scanners."""

import re
from io import BytesIO
from pathlib import Path

_CONFIG = ("config", "--local", "--includes", "--null", "--show-origin", "--get")
_BATCH = ("cat-file", "--batch")
_KIND = ("cat-file", "--batch-check=%(objecttype)")
_REVISIONS = ("rev-list", "--stdin", "--")
_INPUT = frozenset({_BATCH, _KIND, _REVISIONS})
_FIXED = _INPUT | frozenset(
    {
        ("var", "GIT_AUTHOR_IDENT"),
        (*_CONFIG, "user.name"),
        (*_CONFIG, "user.email"),
        ("var", "GIT_COMMITTER_IDENT"),
        ("ls-files", "--cached", "--full-name", "-z"),
        ("ls-files", "--stage", "-z"),
        ("ls-files", "--others", "--exclude-standard", "-z"),
        ("rev-parse", "--verify", "-q", "HEAD"),
        ("rev-parse", "--path-format=absolute", "--show-toplevel"),
        ("rev-parse", "--path-format=absolute", "--git-common-dir"),
        ("rev-parse", "--is-shallow-repository"),
        ("rev-parse", "--show-object-format"),
        ("rev-list", "--all"),
        ("for-each-ref", "--format=%(objecttype) %(objectname)"),
        (
            "diff",
            "--cached",
            "--no-ext-diff",
            "--no-textconv",
            "--no-renames",
            "--name-only",
            "--diff-filter=ACMT",
            "-z",
        ),
    },
)
_DIFF_TREE = (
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
)
_OID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")


def _range(base: str, tip: str) -> bool:
    return (
        len(base) == len(tip)
        and _OID.fullmatch(base) is not None
        and _OID.fullmatch(tip) is not None
    )


def _query(args: tuple[str, ...]) -> bool:
    if args in _FIXED:
        return True
    match args:
        case ["-C", root, "status", "--porcelain=v1"]:
            path = Path(root)
            return path.is_absolute() and ".." not in path.parts and str(path) == root
        case (
            ["cat-file", "blob", oid]
            | ["ls-tree", "-rz", oid]
            | ["ls-tree", "-r", "-z", oid, "--", "mise/", "config/mise/"]
        ):
            return _OID.fullmatch(oid) is not None
        case ["diff-tree", *_, base, tip, "--"] if args[:-3] == _DIFF_TREE:
            return (
                _OID.fullmatch(tip) is not None
                if base == "--root"
                else _range(base, tip)
            )
        case _:
            return False


def _valid_request(args: tuple[str, ...], data: bytes) -> bool:
    if not data.isascii() or (data and not data.endswith(b"\n")):
        return False
    if args == _BATCH:
        # An empty history has no records. Check large requests line by line.
        return all(_OID.fullmatch(line[:-1].decode("ascii")) for line in BytesIO(data))
    request = data[:-1].decode("ascii")
    if args == _REVISIONS and "^{commit}.." in request:
        base, _, tip = request.partition("^{commit}..")
        return _range(base, tip)
    return _OID.fullmatch(request) is not None


def validate_git(args: list[str], *, data: object = None) -> None:
    """Validate Git arguments and any required stdin records together."""
    query = tuple(args)
    valid = all(isinstance(arg, str) and "\0" not in arg for arg in query)
    if not valid or not _query(query):
        msg = "Unsupported Git query"
        raise ValueError(msg)
    if query in _INPUT and (
        not isinstance(data, bytes) or not _valid_request(query, data)
    ):
        msg = "Unsupported Git input"
        raise ValueError(msg)
