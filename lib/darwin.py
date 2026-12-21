# Copyright (c) 2026 frank30941
"""Validate, stage and build only reviewed Darwin sources."""

import json
import runpy
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
local_account = runpy.run_path(str(ROOT / "lib/local_account.py"))["local_account"]
NIX = "/nix/var/nix/profiles/default/bin/nix"
FILES = {
    "flake.nix",
    "flake.lock",
    "hosts/darwin.nix",
    "homebrew-manifest.nix",
    "modules/darwin/homebrew.nix",
    "modules/darwin/disk-watch.nix",
    "modules/darwin/disk-watch.pl",
    "skills-manager-cli.nix",
}


def check_output(argv: list[str], **options: object) -> bytes | str:
    """Load the checked process API only for commands that need it."""
    return runpy.run_path(str(ROOT / "lib/checked_process.py"))["check_output"](
        argv,
        **options,
    )


def check_files() -> None:
    """Verify the Nix input allowlist and reject links."""
    if (ROOT / "nix").is_symlink():
        msg = "Symlink at nix source root"
        raise RuntimeError(msg)
    paths = list((ROOT / "nix").rglob("*"))
    if any(p.is_symlink() for p in paths):
        msg = "Symlink inside nix source; review before building"
        raise RuntimeError(msg)
    actual = {str(p.relative_to(ROOT / "nix")) for p in paths if p.is_file()}
    if actual != FILES:
        msg = "Nix input file list changed; review before building"
        raise RuntimeError(msg)


def clean_source() -> None:
    """Require a clean checkout before building."""
    check_files()
    status = check_output(
        ["/usr/bin/git", "-C", str(ROOT), "status", "--porcelain=v1"],
        text=True,
    )
    if status:
        msg = (
            "Commit reviewed changes locally before building; working tree is not clean"
        )
        raise RuntimeError(msg)


@contextmanager
def nix_source() -> Iterator[Path]:
    """Stage reviewed inputs and public account fields for pure evaluation."""
    check_files()
    account = local_account()
    with tempfile.TemporaryDirectory(prefix="dotfiles-nix-") as tmp:
        source = Path(tmp).resolve()
        for name in sorted(FILES):
            target = source / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / "nix" / name, target)
        (source / "account.json").write_text(json.dumps(account))
        yield source


DARWIN_TARGET = "darwinConfigurations.local.system"
NIX_COMMANDS = {
    "darwin-preview": (DARWIN_TARGET, "build", "--dry-run", "--no-link"),
    "darwin-build": (DARWIN_TARGET, "build", "--no-link", "--print-out-paths"),
    "darwin-brewfile": (
        "darwinConfigurations.local.config.homebrew.brewfile",
        "eval",
        "--raw",
    ),
}


def nix_output(mode: str) -> str:
    """Capture the selected Nix operation on a temporary source tree."""
    clean_source()
    target, *args = NIX_COMMANDS[mode]
    with nix_source() as source:
        return check_output(
            [
                NIX,
                *args,
                "--no-update-lock-file",
                "--no-write-lock-file",
                f"path:{source}#{target}",
            ],
            text=True,
        )
