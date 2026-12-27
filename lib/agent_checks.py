# Copyright (c) 2026 Dotfiles contributors
"""Inspect local review prerequisites and select complementary verification tools."""

import json
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RISKS = {
    "go-memory": ("go-race",),
    "interleaving": ("tlc",),
    "state": ("tlc",),
    "retry": ("tlc",),
    "transaction": ("tlc", "integration"),
    "integration": ("integration",),
    "ordinary": ("project-tests",),
}
JUDGE = "agent-config/skills/pi-judge/scripts/judge.py"
TLC = "integrations/tlc/check.py"
REPORTS = {
    JUDGE: ("send guards", "three tiers for OpenAI parent", "automatic tier keywords"),
    TLC: ("Java executable", "TLC checksum"),
}


def plan(risks: list[str]) -> int:
    """Combine observed risks without taking commands or project data."""
    if (
        not risks
        or set(risks) - RISKS.keys()
        or ("ordinary" in risks and len(set(risks)) > 1)
    ):
        sys.stderr.write("Usage: dotfiles verify-plan " + "|".join(RISKS) + " ...\n")
        return 2
    selected = {tool for risk in risks for tool in RISKS[risk]}
    for tool in ("go-race", "tlc", "integration", "project-tests"):
        if tool in selected:
            sys.stdout.write(tool + "\n")
    return 0


def linked(entry: Path, source: Path) -> bool:
    """Check the managed target without loading deployed code."""
    try:
        return source.is_file() and entry.resolve(strict=True) == source
    except (OSError, RuntimeError):
        return False


def validate_command(argv: list[str], _options: dict) -> None:
    """Only run a known offline entry point with the current interpreter."""
    for script in REPORTS:
        if argv == [sys.executable, "-IB", str(ROOT / script), "--offline-check"]:
            return
    msg = "Unsupported diagnostic command"
    raise ValueError(msg)


def report(script: str) -> dict[str, bool]:
    """Accept only the complete offline report and matching exit status."""
    labels = REPORTS[script]
    runner = runpy.run_path(str(ROOT / "lib/checked_process.py"))["ProcessRunner"]
    result = runner(validate_command).run_process(
        [sys.executable, "-IB", ROOT / script, "--offline-check"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=10,
        env={"HOME": str(Path.home())},
    )
    data = json.loads(result.stdout)
    if (
        not isinstance(data, dict)
        or data.keys() != set(labels)
        or not all(isinstance(value, bool) for value in data.values())
        or result.returncode != int(not all(data.values()))
    ):
        msg = "Invalid diagnostic report"
        raise ValueError(msg)
    return {key: data[key] for key in labels}


def doctor() -> int:
    """Report only fixed labels, never routing data or local paths."""
    home = Path.home()
    config = ROOT / "agent-config"
    checks = {}
    for client in (".codex", ".pi/agent"):
        checks[client + " instructions"] = linked(
            home / client / "AGENTS.md",
            config / "AGENTS.md",
        )
    for name in ("arena", "pi-judge"):
        checks[name] = linked(
            home / ".agents/skills" / name / "SKILL.md",
            config / "skills" / name / "SKILL.md",
        )
    checks["judge runner"] = linked(
        home / ".agents/skills/pi-judge/scripts/judge.py",
        config / "skills/pi-judge/scripts/judge.py",
    )
    pi = shutil.which("pi")
    checks["Pi executable"] = bool(pi and Path(pi).is_absolute())
    checks.update(report(JUDGE))
    checks.update(report(TLC))
    for label, ok in checks.items():
        sys.stdout.write(("PASS " if ok else "FAIL ") + label + "\n")
    sys.stdout.write("UNKNOWN runtime, subscription and human approval; offline only\n")
    return int(not all(checks.values()))


def main(args: list[str]) -> int:
    """Keep selection independent of local installation and model access."""
    if args[0] == "verify-plan":
        return plan(args[1:])
    try:
        return doctor()
    except (
        OSError,
        ValueError,
        RuntimeError,
        KeyError,
        SyntaxError,
        ImportError,
        subprocess.TimeoutExpired,
    ):
        sys.stderr.write("ERROR agent diagnostics incomplete; no repair attempted\n")
        return 2
