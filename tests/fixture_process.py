# Copyright (c) 2026 frank30941
"""Keep fixture-only executable and argument permissions out of production."""

import runpy
import sys
from functools import cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
ProcessRunner = runpy.run_path(str(HERE.parent / "bin/checked_process.py"))[
    "ProcessRunner"
]


@cache
def _policy(module: str) -> dict:
    return runpy.run_path(str(HERE / module))


def validate_fixture(argv: list[str], _options: dict | None = None) -> None:
    """Select the test policy by exact executable path."""
    if argv[0] == "/usr/bin/git":
        _policy("fixture_git.py")["validate_git"](argv[1:])
    elif argv[0] == sys.executable:
        _policy("fixture_python.py")["validate_python"](argv[1:])
    else:
        _policy("fixture_tools.py")["validate_command"](argv)


fixtures = ProcessRunner(validate_fixture)
run_process = fixtures.run_process
check_output = fixtures.check_output
