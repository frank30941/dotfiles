# Copyright (c) 2026 frank30941
"""Git argument policy for disposable test repositories only."""

import re
from pathlib import Path
from tempfile import gettempdir

_SOURCE = Path(__file__).resolve().parents[1] / "config/git"
_PROFILES = frozenset(
    str(_SOURCE / f"{name}.conf") for name in ("public", "personal", "work")
)
_FIXED = frozenset(
    {
        ("init", "-q"),
        (
            "add",
            "--",
            "nix",
            "bin/dotfiles",
            "lib/darwin.py",
            "lib/local_account.py",
            "lib/checked_process.py",
            "lib/git_commands.py",
            ".gitignore",
        ),
        ("add", "-f", "--", "bin/dotfiles", "nix", ".pre-commit-config.yaml"),
        ("status", "--porcelain"),
        ("ls-files", "--stage", "-z"),
        ("config", "core.hooksPath", "/dev/null"),
        ("config", "--unset", "core.hooksPath"),
        ("config", "user.name", "Policy test"),
        ("config", "user.email", "policy@example.invalid"),
        ("config", "commit.gpgsign", "false"),
        ("commit", "-q", "-F", "-"),
        ("commit", "--allow-empty", "-q", "-F", "-"),
        ("commit", "--allow-empty", "-qm", "fixture"),
        ("tag", "-a", "note", "-F", "-"),
        ("tag", "-a", "identity", "-F", "-"),
        ("config", "--local", "--unset-all", "include.path"),
        ("config", "--local", "user.name", "Sample User"),
        (
            "config",
            "--local",
            "user.email",
            "12345+sample-user@users.noreply.github.com",
        ),
        ("mv", "mise/tools.toml", "mise/renamed.toml"),
        ("update-ref", "-d", "HEAD"),
        ("checkout", "-q", "-b", "clean", "HEAD~2"),
        ("write-tree",),
        ("show", ":hidden-marker.md"),
        (
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-qm",
            "fixture",
        ),
    },
)


def _temporary(value: str) -> bool:
    path = Path(value)
    base = Path(gettempdir()).resolve()
    return (
        path.is_absolute() and ".." not in path.parts and base in path.resolve().parents
    )


def _relative(value: str) -> bool:
    # Newlines and non-ASCII characters are intentional scanner test cases.
    path = Path(value)
    return (
        bool(path.parts)
        and not path.is_absolute()
        and not value.startswith(":")
        and ".." not in path.parts
        and not any(char in value for char in "*?[")
    )


def _identity(args: list[str]) -> bool:
    match args:
        case ["var", role]:
            return role in {"GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"}
        case ["-c", include, "var", role]:
            return include in {
                f"include.path={path}" for path in _PROFILES
            } and _identity(["var", role])
        case ["config", "--local", "include.path", path] | [
            "config",
            "--local",
            "--add",
            "include.path",
            path,
        ]:
            return path in _PROFILES
        case [
            "-c",
            "core.hooksPath=/dev/null",
            "worktree",
            "add",
            "-q",
            "--detach",
            path,
        ]:
            return _temporary(path)
        case _:
            return args in (
                ["config", "user.email"],
                ["config", "--local", "user.email", "override@example.invalid"],
                [
                    "-c",
                    "core.hooksPath=/dev/null",
                    "-c",
                    "commit.gpgsign=false",
                    "commit",
                    "-q",
                    "--allow-empty",
                    "-m",
                    "test fixture",
                ],
            )


def _paths(args: list[str]) -> bool:
    match args:
        case ["init", "-q", path] | ["init", "-q", "--template=", path]:
            return _temporary(path)
        case ["-C", path, *command]:
            return _temporary(path) and _identity(command)
        case ["config", "--no-includes", "--file", path, "--list"]:
            return path in _PROFILES
        case ["config", "--local", "--add", "include.path", path]:
            return _temporary(path) and path.endswith("/config/git/public.conf")
        case ["config", "--local", "include.path", path]:
            return _temporary(path) and path.endswith(
                "/.config/dotfiles/git-public.conf",
            )
        case _:
            return False


# Only these Git operations accept one fixture path after --.
_PATH_INPUT = {
    ("add",),
    ("add", "-f"),
    ("rm",),
    ("rm", "-q"),
    ("update-index", "--force-remove"),
}


def _index(args: list[str]) -> bool:
    match args:
        case [*prefix, "--", path]:
            # check-ignore -z would also change stdout.
            return (
                tuple(prefix) in _PATH_INPUT or prefix == ["check-ignore"]
            ) and _relative(path)
        case ["update-ref", "refs/snapshots/fixture", tree]:
            return re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", tree) is not None
        case ["commit", "-qm", subject]:
            return subject in {
                "fixture",
                "deletion",
                "reviewed examples",
                "same blob at two paths",
                "baseline",
                "fixture base",
                "fixture only",
                "fixture deletion",
            }
        case ["rev-parse", tag]:
            return tag in {"note", "identity", "HEAD"}
        case _:
            return False


def validate_git(args: list[str]) -> None:
    """Validate test-only Git operations without printing fixture data."""
    if not all(isinstance(arg, str) and "\0" not in arg for arg in args) or not (
        tuple(args) in _FIXED or _paths(args) or _index(args)
    ):
        msg = "Unsupported fixture Git command"
        raise ValueError(msg)
