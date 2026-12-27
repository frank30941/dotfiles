# Copyright (c) 2026 Dotfiles contributors
"""Offline checks for TLC status handling and the synthetic stock example."""

import runpy
import subprocess
import sys
from pathlib import Path

import pytest
from hamcrest import assert_that, equal_to

ROOT = Path(__file__).resolve().parents[2] / "integrations/tlc"
CHECK = ROOT / "check.py"
classify = runpy.run_path(str(CHECK))["classify"]
SUCCESS = "Model checking completed. No error has been found."


@pytest.mark.parametrize(
    ("code", "message", "expected"),
    [
        (0, SUCCESS, 0),
        (0, "Stopped", 2),
        (11, "deadlock", 1),
        (12, "invariant", 1),
        (13, "liveness", 1),
        (150, SUCCESS, 2),
    ],
)
def test_status(code: int, message: str, expected: int) -> None:
    """Do not confuse an aborted check with a pass."""
    assert_that(classify(code, message), equal_to(expected))


def test_config_pair() -> None:
    """Hold every property and bound constant across the comparison."""
    broken = (ROOT / "stock/broken.cfg").read_text()
    fixed = (ROOT / "stock/fixed.cfg").read_text()
    assert_that(broken.count("Atomic = FALSE"), equal_to(1))
    assert_that(broken.replace("Atomic = FALSE", "Atomic = TRUE"), equal_to(fixed))


def test_reject_wrong_jar(tmp_path: Path) -> None:
    """Never execute a substituted tool."""
    jar = tmp_path / "sample.jar"
    jar.write_bytes(b"synthetic")
    result = subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-IB",
            str(CHECK),
            "--java",
            sys.executable,
            "--jar",
            str(jar),
            "--self-test",
        ],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        timeout=10,
    )
    assert_that(result.returncode, equal_to(2))
    assert_that(result.stderr, equal_to(b"Unexpected TLC jar checksum\n"))
    assert_that(list(tmp_path.iterdir()), equal_to([jar]))
