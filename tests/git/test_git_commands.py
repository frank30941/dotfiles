# Copyright (c) 2026 frank30941
"""Exercise the production Git command policy without running Git."""

import runpy
from pathlib import Path

import pytest

validate_git = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "lib/git_commands.py"),
)["validate_git"]
SHA1 = "a" * 40
SHA256 = "b" * 64
DIFF_TREE = [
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
]


@pytest.mark.parametrize(
    "args",
    [
        ["rev-parse", "--path-format=absolute", "--git-common-dir"],
        [
            "config",
            "--local",
            "--includes",
            "--null",
            "--show-origin",
            "--get",
            "user.email",
        ],
        ["-C", "/fixture repo", "status", "--porcelain=v1"],
        ["cat-file", "blob", SHA256],
        ["rev-list", "--stdin", "--"],
        ["ls-tree", "-r", "-z", SHA256, "--", "mise/", "config/mise/"],
        [*DIFF_TREE, "--root", SHA256, "--"],
        [*DIFF_TREE, SHA1, SHA1, "--"],
    ],
)
def test_queries(args: list[str]) -> None:
    """Permit the expected index, object and ref queries only."""
    validate_git(args, data=SHA1.encode() + b"\n")


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["push"],
        ["-c", "alias.x=sample", "x"],
        ["-C", "repo", "status", "--porcelain=v1"],
        ["-C", "/repo/../other", "status", "--porcelain=v1"],
        ["ls-files", "--stage", "-z", "--debug"],
        ["cat-file", "blob", "--filters"],
        ["cat-file", "tag", SHA1],
        ["cat-file", "commit", SHA1],
        ["cat-file", "-t", SHA256],
        ["rev-list", SHA1 + "^{commit}.." + SHA1, "--"],
        ["cat-file", "blob", SHA1 + "\n"],
        ["cat-file", "blob", SHA1[:12]],
        ["check-ref-format", "--branch"],
        ["check-ref-format", "refs/heads/.hidden"],
        ["check-ref-format", "refs/heads/a..b"],
        ["check-ref-format", "refs/heads/bad\0"],
        ["rev-list", SHA256 + "^{commit}.." + SHA1, "--"],
        ["rev-list", "HEAD", "--"],
        ["ls-tree", "-r", "-z", SHA256, "--", "other/"],
        [*DIFF_TREE, SHA1, SHA256, "--"],
        [*DIFF_TREE, "--root", SHA1, "--", "extra"],
    ],
)
def test_forbidden_queries(args: list[str]) -> None:
    """Reject unexpected options and avoid reflecting input in diagnostics."""
    with pytest.raises(ValueError, match=r"^Unsupported Git query$"):
        validate_git(args)


@pytest.mark.parametrize(
    "ref",
    [
        b"refs/heads/feature/test",
        b"refs/tags/v1.0",
        b"refs/heads/\xff",
        b"refs/heads/--option",
    ],
)
def test_full_push_refs(ref: bytes) -> None:
    """Accept fully qualified names including non-UTF-8 bytes."""
    valid = runpy.run_path(
        str(Path(__file__).resolve().parents[2] / "lib/pii/push.py"),
    )["_valid_ref"]
    if not valid(ref):
        pytest.fail("valid ref rejected")


@pytest.mark.parametrize(
    "suffix",
    [
        b"",
        b"/empty",
        b"double//slash",
        b"dot.",
        b".hidden",
        b"bad.lock/test",
        b"a..b",
        b"@{1}",
        b"tab\t",
        b"x\x7f",
        b"back\\slash",
        b"re*vision",
        b"colon:name",
        b"bracket[1]",
        b"name?",
        b"branch^",
        b"~",
        b"space here",
    ],
)
def test_invalid_push_refs(suffix: bytes) -> None:
    """Reject malformed updates before issuing any Git query."""
    push = runpy.run_path(str(Path(__file__).resolve().parents[2] / "lib/pii/push.py"))
    if push["_valid_ref"](b"refs/heads/" + suffix):
        pytest.fail("invalid ref accepted")
