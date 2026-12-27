# Copyright (c) 2026 frank30941
"""Run read-only dotfiles diagnostics and summarize their results."""

import runpy
import sys
from collections.abc import Callable, Mapping
from pathlib import Path

from lib.doctor import darwin, mise
from lib.doctor.paths import check_home_loaders
from lib.doctor.privacy import check_pii
from lib.doctor.pyinstaller import check_pyinstaller
from lib.mise_paths import mise_data_dir


def diagnose(
    root: Path,
    home: Path,
    env: Mapping[str, str],
    emit: Callable = print,
    error: Callable | None = None,
) -> int:
    """Report configuration problems and return the diagnostic exit code."""
    if error is None:

        def error(message: str) -> None:
            sys.stderr.write(message + "\n")

    counts = dict.fromkeys(("PASS", "WARN", "FAIL", "UNKNOWN"), 0)
    emit(
        "Read-only doctor: repo declarations, PII checks, Darwin "
        "generation, disk-watch, uv PyInstaller, shell entries and inherited PATH.",
    )
    emit(
        "PASS = check passed; WARN = review needed; FAIL "
        "= broken requirement; UNKNOWN = not verified.",
    )
    emit(
        "The only system query is launchctl print for the "
        "disk-watch label. No activation, hooks, network or repairs.",
    )

    def report(level: str, name: str, detail: str) -> None:
        counts[level] += 1
        emit(f"{level} {name}: {detail}")

    try:
        versions = runpy.run_path(str(root / "lib/tool_versions.py"))
        check_version = versions["check_version"]
        tools = mise.declarations(
            root,
            versions["parse_tools"],
            check_version,
            report,
            counts,
        )
        payload = darwin.check_darwin_source(root, report)
        darwin.check_darwin_live(home, payload, report)
        check_home_loaders(root, home, env, report)
        check_pii(root, home, report)
        check_pyinstaller(root, home, env, report)

        data = mise_data_dir(home, env)
        checks = mise.ToolChecks(root, data, env, report, check_version)
        checks.inspect(tools, emit)
        report(
            "UNKNOWN",
            "scope",
            "project overrides, aliases/functions, runtime versions, "
            "private .zshrc, hook execution, MCP and network not inspected",
        )
    except (OSError, RuntimeError, ValueError):
        error(
            "ERROR doctor: diagnostic could not complete; "
            "no repair attempted (exit 2).",
        )
        return 2
    emit("Summary: " + ", ".join(f"{key}={value}" for key, value in counts.items()))
    if counts["WARN"]:
        emit(
            "Next: review reported differences before "
            "changing settings or activating a generation.",
        )
    if counts["FAIL"]:
        emit(
            "Next: review the reported declaration/entry and its "
            "tool guide; doctor does not reinstall or repair it.",
        )
    emit(
        "For a trusted project, use `mise which <command>` "
        "there to check the executable mise selects.",
    )
    emit(
        "Guide: docs/tool-management-guide.md; "
        "recovery: docs/tool-management-runbook.md.",
    )
    emit(
        "Exit: 1 if FAIL exists, otherwise 0 (WARN/UNKNOWN may "
        "remain); incomplete diagnostics use stderr and exit 2.",
    )
    return int(counts["FAIL"] > 0)
