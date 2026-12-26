# Copyright (c) 2026 frank30941
"""Isolate Skills Manager's HOME, external database and writable metadata."""

import json
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

run_process = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fixture_process.py"),
)["run_process"]

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = "zh-tw-technical-writing"
SAMPLE = "fixture-guides"
GUIDES = ("overview", "examples", "checks")
ROUTE = f"For fixture-project, consult [the sample skill](skills/{SAMPLE}/SKILL.md)."


def prepare(home: Path) -> Path:
    # The CLI detects installed agents by their profile directories.
    """Populate a temporary home with the agent configuration fixtures."""
    for profile in (home / ".codex", home / ".pi/agent"):
        profile.mkdir(parents=True)
    checkout = home / "checkout"
    (checkout / "bin").mkdir(parents=True)
    (checkout / "lib").mkdir()
    shutil.copy2(ROOT / "lib/tool_commands.py", checkout / "lib")
    shutil.copy2(ROOT / "lib/checked_process.py", checkout / "lib")
    shutil.copy2(ROOT / "bin/dotfiles-agent-links", checkout / "bin")
    source = checkout / "agent-config"
    source.mkdir()
    shutil.copy2(ROOT / "agent-config/AGENTS.md", source)
    # Keep the fixture independent of other deployed public skills.
    (source / "local-skills.txt").write_text(f"{PUBLIC}\n")
    library = source / "skills"
    library.mkdir()
    shutil.copytree(
        ROOT / "agent-config/skills" / PUBLIC,
        library / PUBLIC,
        symlinks=True,
    )
    metadata = library / ".skills-manager"
    metadata.mkdir()
    original = ROOT / "agent-config/skills/.skills-manager"
    shutil.copy2(original / "schema.json", metadata)
    (metadata / "skills").mkdir()
    (registration_file,) = [
        file
        for file in (original / "skills").glob("*.json")
        if json.loads(file.read_text())["path"] == PUBLIC
    ]
    shutil.copy2(registration_file, metadata / "skills")
    cli = home / ".local/bin/skills-manager-cli"
    cli.parent.mkdir(parents=True)
    cli.symlink_to((Path.home() / ".local/bin/skills-manager-cli").resolve(strict=True))
    return source


def registration(name: str) -> tuple[str, str]:
    """Build local metadata without reading the user's skill registry."""
    identifier = "00000000-0000-4000-8000-000000000001"
    record = {
        "schema_version": 1,
        "skill_id": identifier,
        "path": name,
        "path_key": name,
        "enabled": True,
        "tags": [],
        "source": {"type": "local", "ref": None, "branch": None, "subpath": None},
    }
    return f"{identifier}.json", json.dumps(record)


def sample_library() -> tuple[str, dict[str, str]]:
    """Provide a synthetic Git snapshot shared by commit and push tests."""
    root = "agent-config/skills"
    registry = f"{root}/.skills-manager"
    filename, data = registration("sample")
    record = f"{registry}/skills/{filename}"
    return record, {
        "agent-config/local-skills.txt": "sample # public\n",
        f"{root}/sample/SKILL.md": "---\nname: sample\n---\n",
        f"{registry}/schema.json": (ROOT / registry / "schema.json").read_text(),
        record: data,
    }


def add_sample(source: Path) -> None:
    """Register a second skill only in the disposable checkout."""
    skill = source / "skills" / SAMPLE
    refs = skill / "references"
    refs.mkdir(parents=True)
    body = f"---\nname: {SAMPLE}\ndescription: Read fixture guides.\n---\n"
    body += "\n# Sample workflow\n"
    for key in GUIDES:
        (refs / f"{key}.md").write_text(f"# Sample guide for {key}\n")
        body += f"\n- [{key}](references/{key}.md)"
    (skill / "SKILL.md").write_text(body + "\n")
    registry = source / "skills/.skills-manager/skills"
    filename, data = registration(SAMPLE)
    (registry / filename).write_text(data)
    with (source / "local-skills.txt").open("a") as manifest:
        manifest.write(f"\n{SAMPLE}\n")
    with (source / "AGENTS.md").open("a") as rules:
        rules.write(f"\n{ROUTE}\n")


def links(home: Path, mode: str, **env: str) -> subprocess.CompletedProcess:
    """Run the link manager against the temporary home."""
    return run_process(
        [sys.executable, "-IB", home / "checkout/bin/dotfiles-agent-links", mode],
        check=False,
        env={"HOME": str(home), "PATH": "/usr/bin:/bin", **env},
        cwd=home,
        capture_output=True,
        text=True,
        timeout=20,
    )
