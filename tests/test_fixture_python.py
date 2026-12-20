# Copyright (c) 2026 frank30941
"""Verify the Python fixture allowlist without launching an interpreter."""

import os
import runpy
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
validate_python = runpy.run_path(str(ROOT / "tests/fixture_python.py"))[
    "validate_python"
]
EXIT = "import sys; print('out'); print('err', file=sys.stderr); sys.exit(7)"
LITERAL = (
    "import os, sys; "
    "sys.stdout.buffer.write(bytes([0]).join(map(os.fsencode, sys.argv[1:])))"
)


def reject(args: list[str]) -> None:
    """Require a diagnostic containing no argument data."""
    with pytest.raises(ValueError, match=r"^Invalid Python fixture command$"):
        validate_python(args)


def test_only_reviewed_inline_programs() -> None:
    """Accept two exact command vectors, never arbitrary Python source."""
    data = ["", "two words", "$(echo expanded)", "*", "$HOME", os.fsdecode(b"\xff")]
    for args in (["-IB", "-c", EXIT], ["-IB", "-c", LITERAL, *data]):
        validate_python(args)
        reject([*args, "--extra"])
    for args in (
        [],
        ["-c", EXIT],
        ["-IB", "-m", "unknown"],
        ["-IB", "-c", EXIT + "; print('unexpected')"],
        ["-IB", "-c", LITERAL],
        ["-IB", "-c", "print('unexpected')"],
        ["-IB", "bin/dotfiles", "pii", "push"],
        ["-IB", str(ROOT / "bin/dotfiles"), "activate"],
    ):
        reject(args)


def test_pii_commands() -> None:
    """Keep test-only script, message and model paths in the same fixture."""
    with tempfile.TemporaryDirectory(prefix="pii fixture ") as tmp:
        home = Path(tmp).resolve()
        root = home / "checkout"
        script = str(root / "bin/dotfiles")
        model = str(home / "hidden-model")
        worker = str(root / "bin/pii_semantic_worker.py")
        base = ["-IB", script, "pii"]
        semantic = [*base, "staged", "--semantic", sys.executable, model]
        for args in (
            [*base, "push"],
            [*base, "current", "--private"],
            [*base, "message", ".git/COMMIT_EDITMSG"],
            [*base, "message", str(root / ".git/COMMIT_EDITMSG")],
            [*semantic, "--page", "2"],
            [*semantic, "--private"],
            ["-IB", worker, model],
        ):
            validate_python(args)
            reject([*args, "--unknown"])
        reject([*base, "push", "--private"])
        reject([*base, "message", "../outside"])
        reject([*base, "staged", "--semantic", "/other/python", model])
        reject([*semantic, "--page", "-1"])
        reject(["-IB", worker, model + "/../other"])
        reject(["-IB", script.replace("/bin/", "/../bin/"), "pii", "push"])
        Path(script).parent.mkdir(parents=True)
        Path(script).symlink_to(home / "other")
        reject([*base, "push"])


def test_other_fixture_commands() -> None:
    """Limit negative CLI tests to their intended invalid mode."""
    with tempfile.TemporaryDirectory(prefix="scanner fixture ") as tmp:
        check = ["-IB", str(Path(tmp) / "checkout/bin/dotfiles"), "secrets"]
        validate_python([*check, "invalid"])
        reject([*check, "--invalid"])
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        agent = ["-IB", str(home / "checkout/bin/dotfiles-agent-links")]
        for mode in ("check", "plan", "link", "rollback"):
            validate_python([*agent, mode])
        for mode in ("install", "retire-legacy", "link-shared", "register-shared"):
            reject([*agent, mode])
        validate_python(["-I", "-B", str(home / ".dotfiles/bin/dotfiles"), "doctor"])
        validate_python(
            [
                "-I",
                "-B",
                str(ROOT / "bin/check-commit-message"),
                str(home / "message"),
            ],
        )
