# Copyright (c) 2026 Dotfiles contributors
"""Inspect local review prerequisites and select complementary verification tools."""

import hashlib
import os
import runpy
import shutil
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


def gates(judge: dict) -> bool:
    """Exercise the same offline guard as the CLI without calling compare."""
    allow = judge["allow_send"]
    if any(
        allow(tier, "id", None, dual=False) for tier in ("standard", "deep", "dual")
    ):
        return False
    for tier, token in (("standard", "changed"), ("dual", "id")):
        try:
            allow(tier, "id", token, dual=False)
        except judge["InvalidError"]:
            continue
        return False
    return allow("standard", "id", "id", dual=False) and allow(
        "dual",
        "id",
        "id",
        dual=True,
    )


def linked(entry: Path, source: Path) -> bool:
    """Check the managed target without loading deployed code."""
    try:
        return source.is_file() and entry.resolve(strict=True) == source
    except (OSError, RuntimeError):
        return False


def doctor() -> int:
    """Report only fixed labels, never routing data or local paths."""
    home = Path.home()
    config = ROOT / "agent-config"
    judge = runpy.run_path(str(config / "skills/pi-judge/scripts/judge.py"))
    tlc = runpy.run_path(str(ROOT / "integrations/tlc/check.py"))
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
    checks["send guards"] = gates(judge)
    try:
        policy = judge["settings"]()
        for tier in ("standard", "deep", "dual"):
            judge["route"](policy, tier, "", "openai")
    except (ValueError, OSError, RuntimeError):
        checks["three tiers for OpenAI parent"] = False
    else:
        checks["three tiers for OpenAI parent"] = True
        checks["automatic tier keywords"] = all(policy["keywords"].values())
    tools = tlc["TOOLS"]
    java = tools / "java"
    checks["Java executable"] = java.is_file() and os.access(java, os.X_OK)
    jar = tools / "tla2tools.jar"
    checks["TLC checksum"] = False
    if jar.is_file():
        with jar.open("rb") as stream:
            checks["TLC checksum"] = (
                hashlib.file_digest(stream, "sha256").hexdigest() == tlc["JAR_SHA256"]
            )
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
    except (OSError, ValueError, RuntimeError, KeyError, SyntaxError, ImportError):
        sys.stderr.write("ERROR agent diagnostics incomplete; no repair attempted\n")
        return 2
