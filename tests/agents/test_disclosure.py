# Copyright (c) 2026 frank30941
"""Offline checks for public startup costs and synthetic model requests."""

import json
import runpy
from pathlib import Path

import pytest
from hamcrest import assert_that, equal_to

HERE = Path(__file__).resolve().parent
budget = runpy.run_path(str(HERE / "context_budget.py"))
measure = budget["measure"]
check_guides = runpy.run_path(str(HERE / "agent-skill-loading.py"))["check_guides"]


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """Create a minimal public tree with an unlisted skill."""
    config = tmp_path / "agent-config"
    skill = config / "skills/example"
    skill.mkdir(parents=True)
    (config / "local-skills.txt").write_text("# public\nexample\n")
    (config / "AGENTS.md").write_text("共用")
    (tmp_path / "AGENTS.md").write_text("a")
    (skill / "SKILL.md").write_text("---\nname: example\n---\n正文")
    (skill.parent / "unused").symlink_to(tmp_path)
    return tmp_path


def test_budget(checkout: Path) -> None:
    """Only the two instruction files share the 6 KiB review threshold."""
    limit = 6 * 1024
    report = measure(checkout)
    assert_that(report["shared"], equal_to(6))
    assert_that(report["project"], equal_to(1))
    assert_that(report["startup_bytes"], equal_to(7))
    assert_that(report["budget_bytes"], equal_to(limit))
    assert_that(report["skill_headers"], equal_to(22))
    assert_that(report["deferred_bodies"], equal_to(6))
    project = checkout / "AGENTS.md"
    project.write_bytes(b"x" * (limit - 6))
    assert_that(measure(checkout)["review"], equal_to(obj=False))
    with project.open("ab") as stream:
        stream.write(b"x")
    assert_that(measure(checkout)["review"], equal_to(obj=True))


def test_skill_growth(checkout: Path) -> None:
    """Skill metadata and bodies remain visible without consuming the budget."""
    header = b"---\nname: example\ndescription: " + b"x" * 8192 + b"\n---\n"
    body = b"y" * 8192
    (checkout / "agent-config/skills/example/SKILL.md").write_bytes(header + body)
    report = measure(checkout)
    assert_that(report["skill_headers"], equal_to(len(header)))
    assert_that(report["deferred_bodies"], equal_to(len(body)))
    assert_that(report["startup_bytes"], equal_to(7))
    assert_that(report["review"], equal_to(obj=False))


@pytest.mark.parametrize("manifest", ["example\nexample", "../escape", "unused"])
def test_manifest(checkout: Path, manifest: str) -> None:
    """Reject duplicates, path traversal and linked directories."""
    (checkout / "agent-config/local-skills.txt").write_text(manifest)
    with pytest.raises(ValueError, match=r"^$"):
        measure(checkout)


def test_header(checkout: Path) -> None:
    """Fail closed on unterminated front matter."""
    (checkout / "agent-config/skills/example/SKILL.md").write_text("---\nname: example")
    with pytest.raises(ValueError, match=r"^$"):
        measure(checkout)


def test_guides() -> None:
    """An explicit read exposes just its own result once."""
    target = Path("a.md")
    headings = {target: "# first", Path("b.md"): "# second"}
    item = {"type": "function_call_output", "call_id": "call_1", "output": "# first"}
    followup = json.dumps({"input": [item]})
    check_guides(["{}"], headings, None)
    check_guides(["{}", followup], headings, target)
    with pytest.raises(AssertionError):
        check_guides([followup], headings, None)
    for change in [
        {"output": "# first # second"},
        {"output": "# first # first"},
        {"call_id": "other"},
        {"type": "message"},
        {"output": "", "metadata": "# first"},
    ]:
        with pytest.raises(AssertionError):
            check_guides(
                ["{}", json.dumps({"input": [item | change]})],
                headings,
                target,
            )
