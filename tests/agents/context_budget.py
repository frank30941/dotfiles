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
    """Budget resident instructions only. Report skill headers and bodies separately."""
    shared = source(root, "agent-config/AGENTS.md").stat().st_size
    project = source(root, "AGENTS.md").stat().st_size
    manifest = source(root, "agent-config/local-skills.txt").read_text(encoding="utf-8")
    headers = bodies = 0
    for name in parse_skill_names(manifest):
        skill = source(root, f"agent-config/skills/{name}/SKILL.md")
        size = header_size(skill)
        headers += size
        bodies += skill.stat().st_size - size
    instructions = shared + project
    return {
        "shared": shared,
        "project": project,
        "skill_headers": headers,
        "deferred_bodies": bodies,
        "startup_bytes": instructions,
        "budget_bytes": REVIEW_BYTES,
        "review": instructions > REVIEW_BYTES,
    }


if __name__ == "__main__":
    try:
        report = measure(ROOT)
    except (ValueError, OSError):
        sys.exit("Check public instructions, skill manifest and front matter")
    sys.stdout.write(json.dumps(report) + "\n")
    if report["review"]:
        sys.stdout.write(
            "::warning::Review AGENTS.md and agent-config/AGENTS.md "
            f"({report['startup_bytes']} B exceeds {REVIEW_BYTES} B)\n",
        )
