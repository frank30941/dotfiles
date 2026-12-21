# Copyright (c) 2026 frank30941
"""Exercise check-bootstrap --staged from different working directories."""

import os
import runpy
import shutil
import sys
from pathlib import Path

import pytest
from hamcrest import assert_that, starts_with

ROOT = Path(__file__).resolve().parents[2]
CLI = "bin/check-bootstrap"
REQUIRED = runpy.run_path(str(ROOT / CLI))["REQUIRED"]
check_output = runpy.run_path(str(ROOT / "tests/fixture_process.py"))["check_output"]


def git(repo: Path, *args: str) -> None:
    """Use only the disposable repository and isolated Git configuration."""
    check_output(["/usr/bin/git", *args], cwd=repo, env=dict(os.environ))


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Prepare an initial index and a nested repository with an empty index."""
    monkeypatch.setattr(
        os,
        "environ",
        {
            "HOME": str(tmp_path),
            "PATH": "/usr/bin:/bin",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_TEMPLATE_DIR": "",
        },
    )
    repo = tmp_path / "bootstrap checkout"
    repo.mkdir()
    git(repo, "init", "-q")
    for name in REQUIRED:
        destination = repo / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, destination)
        git(repo, "add", "--", name)
    nested = repo / "other"
    nested.mkdir()
    git(nested, "init", "-q")
    monkeypatch.setattr(sys, "argv", [str(repo / CLI), "--staged"])
    return repo


@pytest.mark.parametrize("directory", [".", "docs/setup", "other"])
def test_staged_from_subdirectory(
    checkout: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    directory: str,
) -> None:
    """Always check the CLI checkout, even from another repository."""
    monkeypatch.chdir(checkout / directory)
    cli = str(checkout / CLI)
    runpy.run_path(cli, run_name="__main__")
    assert_that(capsys.readouterr().out, starts_with("PASS:"))
    git(checkout, "update-index", "--force-remove", "--", "lib/context.py")
    with pytest.raises(SystemExit, match=r"lib/context\.py"):
        runpy.run_path(cli, run_name="__main__")


@pytest.mark.parametrize("staged", [False, True])
def test_redirected_lib(checkout: Path, tmp_path: Path, *, staged: bool) -> None:
    """Reject an external parent even when the parser matches the index."""
    library = checkout / "lib"
    outside = tmp_path / "outside"
    library.rename(outside)
    library.symlink_to(outside, target_is_directory=True)
    check = runpy.run_path(str(ROOT / CLI))["check_checkout"]
    with pytest.raises(ValueError, match="lib/backup_example"):
        check(checkout, staged=staged)


def test_staged_helper_redirect(checkout: Path, tmp_path: Path) -> None:
    """Check the CLI's own helper before loading it to inspect the index."""
    helper = checkout / "lib/checked_process.py"
    outside = tmp_path / "outside.py"
    helper.rename(outside)
    helper.symlink_to(outside)
    with pytest.raises(SystemExit, match=r"lib/checked_process\.py"):
        runpy.run_path(str(checkout / CLI), run_name="__main__")
