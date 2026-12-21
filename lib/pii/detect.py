# Copyright (c) 2026 frank30941
"""Return only rule IDs and line numbers from the verified Gitleaks binary."""

import runpy
import subprocess
from pathlib import Path

gitleaks = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "lib/gitleaks.py"),
)
scanner = gitleaks["scanner"]
RULES = frozenset(("PII-001", "PII-002", "PII-005", "PII-007"))


def detect(tool: Path, tmp: str, data: bytes) -> set[tuple[str, int]]:
    """Use scanner()'s verified tool and a caller-owned empty temporary directory."""
    try:
        return _scan(tool, tmp, data)
    except (
        OSError,
        subprocess.SubprocessError,
        ValueError,
        KeyError,
        TypeError,
        RecursionError,
    ):
        raise ValueError from None


def _scan(tool: Path, tmp: str, data: bytes) -> set[tuple[str, int]]:
    findings = gitleaks["scan"](tool, tmp, data, pii=True)
    lines = data.count(b"\n") + 1
    matches = set()
    for finding in findings:
        rule, line = finding["RuleID"], finding["StartLine"]
        if rule not in RULES or type(line) is not int or not 1 <= line <= lines:
            raise ValueError
        matches.add((rule, line))
    return matches
