# Copyright (c) 2026 frank30941
"""Check the bootstrap policy using a temporary Git index without hooks."""

import os
import runpy
from collections.abc import Callable
from pathlib import Path

import pytest
from hamcrest import assert_that, equal_to

ROOT = Path(__file__).resolve().parents[2]
policy = runpy.run_path(str(ROOT / "bin/check-bootstrap"))
process = runpy.run_path(str(ROOT / "tests/fixture_process.py"))


@pytest.mark.parametrize(
    "command",
    [
        "bin/lint --bootstrap",
        "python3 -IB tests/governance/architecture.py",
        "alint check --untrusted --config .alint.yml",
    ],
)
def test_checks_run_independently_after_checkout(command: str) -> None:
    """Report each check even when an earlier check fails."""
    workflow = ROOT / ".github/workflows/governance.yml"
    lines = [line.strip() for line in workflow.read_text().splitlines()]
    guard = "if: ${{ !cancelled() && steps.checkout.outcome == 'success' }}"
    assert_that(lines[lines.index(f"run: {command}") - 1], equal_to(guard))


def test_example_digest() -> None:
    """A changed example must fail even when it still has valid syntax."""
    guide = policy["GUIDE"]
    data = {name: (ROOT / name).read_bytes() for name in policy["REQUIRED"]}
    policy["check"](data.__getitem__)
    data[guide] = data[guide].replace(b"os.umask(0o077)", b"os.umask(0o022)")
    with pytest.raises(ValueError, match="digest"):
        policy["check"](data.__getitem__)


@pytest.fixture
def staged_git(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[..., None]:
    """Prepare a local index missing only the context module."""
    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.chdir(other)
    monkeypatch.setattr(os, "environ", {"PATH": "/usr/bin:/bin"})
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_TEMPLATE_DIR", "")

    def git(*args: str) -> None:
        process["check_output"](
            ["/usr/bin/git", *args],
            cwd=tmp_path,
            env=dict(os.environ),
        )

    git("init", "-q")
    module = "lib/context.py"
    for name in policy["REQUIRED"]:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / name).read_bytes())
        if name in ("bin/dotfiles", "bin/lint"):
            target.chmod(0o755)
        if name != module:
            git("add", "--", name)
    return git


def test_index(tmp_path: Path, staged_git: Callable[..., None]) -> None:
    """Untracked and working tree copies cannot mask missing or redirected files."""
    git = staged_git
    policy["check_checkout"](tmp_path)
    module = "lib/context.py"
    with pytest.raises(ValueError, match="lib/context"):
        policy["check_checkout"](tmp_path, staged=True)
    git("add", "--", module)
    guide = tmp_path / policy["GUIDE"]
    guide.write_text("unstaged draft")
    policy["check_checkout"](tmp_path, staged=True)
    assert_that(guide.read_text(), equal_to("unstaged draft"))
    for command in ("bin/dotfiles", "bin/lint"):
        entry = tmp_path / command
        entry.chmod(0o644)
        git("add", "--", command)
        entry.chmod(0o755)
        with pytest.raises(ValueError, match=f"executable.*{command}"):
            policy["check_checkout"](tmp_path, staged=True)
        git("add", "--", command)
    path = tmp_path / module
    path.unlink()
    path.symlink_to("bootstrap.py")
    git("add", "--", module)
    with pytest.raises(ValueError, match="lib/context"):
        policy["check_checkout"](tmp_path, staged=True)


@pytest.mark.parametrize("state", ["missing", "empty", "link"])
def test_worktree_dependency(tmp_path: Path, staged_git: Callable, state: str) -> None:
    """Do not fall back to the index or the tool's checkout for missing sources."""
    name = "lib/context.py"
    staged_git("add", "--", name)
    path = tmp_path / name
    path.unlink()
    if state == "empty":
        path.write_bytes(b" \n")
    if state == "link":
        path.symlink_to("bootstrap.py")
    with pytest.raises(ValueError, match="lib/context"):
        policy["check_checkout"](tmp_path)
    policy["check_checkout"](tmp_path, staged=True)


@pytest.mark.parametrize("changed", ["index", "worktree"])
def test_parser_mismatch(
    tmp_path: Path,
    staged_git: Callable[..., None],
    changed: str,
) -> None:
    """Reject both mismatches before executing either altered parser."""
    staged_git("add", "--", "lib/context.py")
    name = "lib/backup_example.py"
    parser = tmp_path / name
    reviewed = parser.read_bytes()
    marker = tmp_path / "executed"
    parser.write_text(
        "from pathlib import Path\n"
        f"Path({str(marker)!r}).touch()\n"
        'raise AssertionError("unexpected parser execution")\n',
    )
    if changed == "index":
        staged_git("add", "--", name)
        parser.write_bytes(reviewed)
    with pytest.raises(ValueError, match=r"lib/backup_example\.py"):
        policy["check_checkout"](tmp_path, staged=True)
    assert_that(not marker.exists())


@pytest.mark.parametrize("command", ["bin/dotfiles", "bin/lint"])
def test_worktree_mode(
    tmp_path: Path,
    staged_git: Callable[..., None],
    command: str,
) -> None:
    """An executable in the index cannot mask missing worktree permissions."""
    staged_git("add", "--", "lib/context.py")
    entry = tmp_path / command
    entry.chmod(0o644)
    with pytest.raises(ValueError, match=f"executable.*{command}"):
        policy["check_checkout"](tmp_path)
    policy["check_checkout"](tmp_path, staged=True)
    entry.chmod(0o755)
    policy["check_checkout"](tmp_path)


@pytest.mark.parametrize("helper", ["tests/fixture_git.py", "tests/fixture_process.py"])
def test_missing_fixture(helper: str) -> None:
    """Include helpers required by the bootstrap policy tests."""
    data = {name: b"fixture" for name in policy["REQUIRED"] if name != helper}
    with pytest.raises(ValueError, match=helper):
        policy["check"](data.__getitem__)
