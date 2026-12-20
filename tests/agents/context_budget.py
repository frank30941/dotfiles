# Copyright (c) 2026 frank30941
"""Count public source bytes without loading profiles or invoking clients."""

import json
import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
parse_skill_names = runpy.run_path(str(ROOT / "lib/public_skills.py"))[
    "parse_skill_names"
]
SUMMARY_BYTES = 96
REVIEW_BYTES = 6 * 1024


def source(root: Path, relative: str) -> Path:
    """Reject links at any level before inspecting a public file."""
    path = root
    for part in Path(relative).parts:
        path /= part
        if path.is_symlink():
            raise ValueError
    if not path.is_file():
        raise ValueError
    return path


def header_size(path: Path) -> int:
    """Stop at the closing front matter delimiter."""
    with path.open("rb") as stream:
        if stream.readline().rstrip(b"\r\n") != b"---":
            raise ValueError
        for line in stream:
            if line.rstrip(b"\r\n") == b"---":
                return stream.tell()
    raise ValueError


def measure(root: Path) -> dict:
    """Report startup costs separately from deferred skill bodies."""
    shared = source(root, "agent-config/AGENTS.md").stat().st_size
    project = source(root, "AGENTS.md").stat().st_size
    manifest = source(root, "agent-config/local-skills.txt").read_text(encoding="utf-8")
    headers = bodies = 0
    for name in parse_skill_names(manifest):
        skill = source(root, f"agent-config/skills/{name}/SKILL.md")
        size = header_size(skill)
        headers += size
        bodies += skill.stat().st_size - size
    total = shared + project + SUMMARY_BYTES + headers
    return {
        "shared": shared,
        "project": project,
        "summary_reserve": SUMMARY_BYTES,
        "skill_headers": headers,
        "deferred_bodies": bodies,
        "startup_bytes": total,
        "budget_bytes": REVIEW_BYTES,
        "review": total > REVIEW_BYTES,
    }


if __name__ == "__main__":
    try:
        report = measure(ROOT)
    except (ValueError, OSError):
        sys.exit("Check public instructions, skill manifest and front matter")
    sys.stdout.write(json.dumps(report) + "\n")
    if report["review"]:
        sys.stdout.write(
            "::warning::Review context growth before increasing the budget\n",
        )
