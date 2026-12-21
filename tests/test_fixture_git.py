# Copyright (c) 2026 frank30941
"""Exercise the disposable-repository command policy without launching Git."""

import runpy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pytest

validate_git = runpy.run_path(str(Path(__file__).with_name("fixture_git.py")))[
    "validate_git"
]
run_process = runpy.run_path(str(Path(__file__).with_name("fixture_process.py")))[
    "run_process"
]


@pytest.mark.parametrize(
    "args",
    [
        ["add", "-f", "--", "private-value\ncopy/file"],
        [
            "add",
            "--",
            "nix",
            "bin/dotfiles",
            "lib/darwin.py",
            "lib/local_account.py",
            "lib/checked_process.py",
            "lib/git_commands.py",
            ".gitignore",
        ],
        ["add", "-f", "--", "bin/dotfiles", "nix", ".pre-commit-config.yaml"],
        ["commit", "--allow-empty", "-q", "-F", "-"],
        ["commit", "-q", "-F", "-"],
        ["show", ":hidden-marker.md"],
        ["update-ref", "refs/snapshots/fixture", "f" * 40],
        ["tag", "-a", "note", "-F", "-"],
        ["config", "core.hooksPath", "/dev/null"],
    ],
)
def test_fixture_queries(args: list[str]) -> None:
    """Allow scanner fixtures including embedded newlines."""
    validate_git(args)


def test_identity_queries() -> None:
    """Only use temporary worktrees and the reviewed profile sources."""
    profile = Path(__file__).resolve().parents[1] / "config/git/personal.conf"
    with TemporaryDirectory() as tmp:
        validate_git(["init", "-q", "--template=", tmp])
        validate_git(
            ["-C", tmp, "-c", f"include.path={profile}", "var", "GIT_AUTHOR_IDENT"],
        )
        with pytest.raises(ValueError, match="Unsupported fixture Git command"):
            validate_git(
                ["-C", tmp, "-c", "include.path=/other", "var", "GIT_AUTHOR_IDENT"],
            )


@pytest.mark.parametrize(
    "args",
    [
        ["push", "origin", "main"],
        ["-C", "/", "var", "GIT_AUTHOR_IDENT"],
        ["config", "core.hooksPath", ".git/hooks"],
        ["config", "--no-includes", "--file", "/other", "--list"],
        ["init", "-q", "/"],
        ["add", "--", ":/"],
        ["add", "--", "../file"],
        ["add", "--", "one", "/other"],
        ["add", "--", "nix", "bin/dotfiles", ".gitignore"],
        ["add", "--", "*.py"],
        ["add", "--", "bad\0path"],
        ["commit", "--no-verify", "-qm", "fixture"],
        ["commit", "-qm", "unexpected message"],
        ["commit", "--allow-empty", "-qm", "fixture", "-m", "example"],
        ["commit", "-q", "-F", "another-file"],
        ["tag", "-a", "note", "-F", "another-file"],
        ["tag", "-a", "HEAD", "-F", "-"],
        ["update-ref", "refs/heads/main", "f" * 40],
        ["rev-parse", "--git-dir"],
    ],
)
def test_unsupported_fixture_queries(args: list[str]) -> None:
    """Reject unexpected repository, pathspec and hook controls."""
    with pytest.raises(ValueError, match=r"^Unsupported fixture Git command$"):
        validate_git(args)


@pytest.mark.parametrize(
    "prefix",
    [
        ["add"],
        ["add", "-f"],
        ["rm"],
        ["rm", "-q"],
        ["update-index", "--force-remove"],
    ],
)
def test_fixture_path_protocol(prefix: list[str]) -> None:
    """Validate paths before converting to Git's NUL-delimited input."""
    base = ["/usr/bin/git", *prefix]
    flags = (
        ["-z", "--stdin"]
        if prefix[0] == "update-index"
        else ["--pathspec-from-file=-", "--pathspec-file-nul"]
    )
    path = b"folder/new\nline\xff"
    with patch("subprocess.run") as backend:
        for argv in ([*base, *flags], [*base, "--", "../file"]):
            with pytest.raises(ValueError, match="Unsupported fixture Git command"):
                run_process(argv)
        backend.assert_not_called()
        run_process([*base, "--", path], check=True, capture_output=True)
        backend.assert_called_once_with(
            [*base, *flags],
            input=path + b"\0",
            check=True,
            shell=False,
            capture_output=True,
        )


@pytest.mark.parametrize(
    ("args", "options"),
    [
        (["add", "--", "file"], {"input": b"caller input"}),
        (["rm", "-q", "--", "file"], {"text": True}),
        (["check-ignore", "--", "line\nbreak"], {}),
        (["add", "-f", "--", "bin/dotfiles", "nix", ".pre-commit-config.yaml"], {}),
    ],
)
def test_fixture_unmodified_commands(args: list[str], options: dict) -> None:
    """Keep caller-controlled streams, check-ignore output and multipath argv."""
    argv = ["/usr/bin/git", *args]
    with patch("subprocess.run") as backend:
        run_process(argv, **options)
        backend.assert_called_once_with(argv, check=False, shell=False, **options)
