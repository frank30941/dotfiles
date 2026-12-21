# Copyright (c) 2026 frank30941
"""Run the verified Gitleaks binary and validate its in-memory report."""

import json
import runpy
from pathlib import Path

process_api = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "lib/checked_process.py"),
)
run_process = process_api["scan"]

FINDINGS_EXIT_CODE = process_api["FINDINGS_EXIT_CODE"]
scanner = process_api["scanner_path"]


def scan(
    tool: Path,
    tmp: str,
    data: bytes,
    *,
    pii: bool = False,
) -> list[dict]:
    """Inspect the selected inputs and return the findings."""
    result = run_process(
        process_api["scanner_command"](tool, pii=pii),
        check=False,
        cwd=tmp,
        env={"HOME": tmp, "TMPDIR": tmp, "PATH": "/usr/bin:/bin"},
        input=data,
        capture_output=True,
        timeout=60,
    )
    if result.returncode not in (0, FINDINGS_EXIT_CODE) or result.stderr:
        raise ValueError
    findings = json.loads(result.stdout)
    if not isinstance(findings, list) or bool(findings) != (
        result.returncode == FINDINGS_EXIT_CODE
    ):
        raise ValueError
    return findings
