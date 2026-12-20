# Copyright (c) 2026 frank30941
"""Accept only the Python invocations used by isolated command-line tests."""

import os
import re
import sys
import tempfile
from pathlib import Path

_BIN = Path(__file__).resolve().parents[1] / "bin"
_LITERAL = (
    "import os, sys; "
    "sys.stdout.buffer.write(bytes([0]).join(map(os.fsencode, sys.argv[1:])))"
)
_EXIT = "import sys; print('out'); print('err', file=sys.stderr); sys.exit(7)"
_MODES = ("staged", "current", "history", "all")


def _fixture(path: str, prefix: str, suffix: str) -> Path | None:
    """Match one named fixture below the temporary root, including macOS aliases."""
    temp = Path(tempfile.gettempdir())
    canonical = temp.resolve()
    for root in (temp, canonical):
        match = re.fullmatch(
            re.escape(str(root / prefix)) + r"([a-z0-9_]+)" + re.escape("/" + suffix),
            path,
        )
        if match:
            home = root / (prefix + match[1])
            if (
                Path(path).parent.resolve() == (canonical / home.name / suffix).parent
                and not Path(path).is_symlink()
            ):
                return home
    return None


def _pii(home: Path, options: list[str]) -> bool:
    if options and options[0] in _MODES and options[-1] == "--private":
        options = options[:-1]
    match options:
        case [mode]:
            return mode in (*_MODES, "push")
        case ["message", path]:
            return path in (
                ".git/COMMIT_EDITMSG",
                str(home / "checkout/.git/COMMIT_EDITMSG"),
            )
        case ["staged", "--semantic", python, model, *page]:
            return (
                python == sys.executable
                and model == str(home / "hidden-model")
                and page in ([], ["--page", "2"], ["--page", "3"])
            )
        case _:
            return False


def _isolated(script: str, args: list[str]) -> bool:
    match args:
        case ["secrets", mode]:
            return (
                mode in (*_MODES, "invalid")
                and _fixture(
                    script,
                    "scanner fixture ",
                    "checkout/bin/dotfiles",
                )
                is not None
            )
        case ["pii", *options]:
            home = _fixture(script, "pii fixture ", "checkout/bin/dotfiles")
            return home is not None and _pii(home, options)
        case ["check" | "plan" | "link" | "rollback"]:
            return (
                _fixture(script, "tmp", "checkout/bin/dotfiles-agent-links") is not None
            )
        case [model]:
            home = _fixture(
                script,
                "pii fixture ",
                "checkout/bin/pii_semantic_worker.py",
            )
            return home is not None and model == str(home / "hidden-model")
        case _:
            return False


_FIXED = {
    ("-IB", "-c", _EXIT),
    (
        "-IB",
        "-c",
        _LITERAL,
        "",
        "two words",
        "$(echo expanded)",
        "*",
        "$HOME",
        os.fsdecode(b"\xff"),
    ),
    ("-IB", str(_BIN / "check-public-commit")),
    ("-B", str(_BIN / "check-supply-chain")),
    (str(_BIN / "dotfiles"), "context"),
    ("-IB", str(_BIN / "dotfiles"), "context"),
    ("-IB", str(_BIN / "dotfiles"), "context", "--summary"),
}


def _allowed(args: list[str]) -> bool:
    match args:
        case ["-IB", script, *options]:
            return _isolated(script, options)
        case ["-I", "-B", script, "doctor"]:
            return _fixture(script, "tmp", ".dotfiles/bin/dotfiles") is not None
        case ["-I", "-B", script, message]:
            return (
                script == str(_BIN / "check-commit-message")
                and _fixture(
                    message,
                    "tmp",
                    "message",
                )
                is not None
            )
        case ["-B", script, "preflight"]:
            return _fixture(script, "dotfiles-source-test-", "bin/dotfiles") is not None
        case ["-B", script, config]:
            return (
                script == str(_BIN / "check-tool-versions")
                and _fixture(
                    config,
                    "dotfiles-version-test-",
                    "tools.toml",
                )
                is not None
            )
        case _:
            return False


def validate_python(args: list[str]) -> None:
    """Validate the full argument vector after the selected Python executable."""
    if (
        not isinstance(args, list)
        or not all(type(arg) is str and "\0" not in arg for arg in args)
        or (tuple(args) not in _FIXED and not _allowed(args))
    ):
        msg = "Invalid Python fixture command"
        raise ValueError(msg)
