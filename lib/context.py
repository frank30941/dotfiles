# Copyright (c) 2026 frank30941
"""Describe the current checkout and command origins without executing tools."""

import json
import os
import runpy
import shutil
import sys
from collections.abc import Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
run_process = runpy.run_path(str(ROOT / "lib/checked_process.py"))["run_process"]
mise_data_dir = runpy.run_path(str(ROOT / "lib/mise_paths.py"))["mise_data_dir"]


def _tool_origins(home: Path) -> Iterator[tuple[str, Path | None, str]]:
    mise = mise_data_dir(home, os.environ)
    directories = {
        ROOT / "bin/mise-cli": "mise-wrapper",
        mise / "shims": "mise-shim",
        home / ".local/bin": "user-bin",
        Path("/opt/homebrew/bin"): "homebrew",
        Path("/usr/bin"): "system",
        Path("/bin"): "system",
        home / ".nix-profile/bin": "nix",
        Path("/nix/var/nix/profiles/default/bin"): "nix",
    }
    if os.environ.get("VIRTUAL_ENV"):
        directories[Path(os.environ["VIRTUAL_ENV"]) / "bin"] = "virtualenv"
    for name in ("node", "python3", "uv", "pnpm"):
        match = shutil.which(name)
        path = Path(match).absolute() if match else None
        if path is None:
            yield name, None, "missing"
            continue
        # A preceding symlink can change what ".." means. Keep the original entry.
        if ".." in path.parts:
            yield name, path, "other"
            continue
        source = directories.get(path.parent, "other")
        if name in ("uv", "pnpm") and path.parent == ROOT / "bin/mise-only":
            source = "mise-only"
        elif source == "other" and path.is_relative_to(mise / "installs"):
            source = "mise-install"
        yield name, path, source


def _write_summary(worktree: str, sources: dict[str, str]) -> None:
    allowed = {
        "mise-only",
        "mise-wrapper",
        "mise-shim",
        "mise-install",
        "user-bin",
        "homebrew",
        "system",
        "nix",
        "virtualenv",
        "missing",
    }
    fields = [f"worktree={worktree}"]
    for name, source in sources.items():
        fields.append(f"{name}={source if source in allowed else 'unknown'}")
    sys.stdout.write(" ".join(fields) + "\n")


def context(*, summary: bool = False) -> None:
    """Describe the checkout and tool origins without running the tools."""
    home = Path.home()

    def display(path: Path) -> str:
        try:
            return str(Path("~") / path.relative_to(home))
        except ValueError:
            return str(path)

    git_unknown = False

    def git_path(option: str, cwd: Path | None = None) -> Path | None:
        nonlocal git_unknown
        result = run_process(
            ["/usr/bin/git", "rev-parse", "--path-format=absolute", option],
            check=False,
            cwd=cwd,
            capture_output=True,
            env={
                "PATH": "/usr/bin:/bin",
                "LC_ALL": "C",
                # Resolve ~/ includes without loading the caller's Git profile.
                "HOME": "/var/empty",
                "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_OPTIONAL_LOCKS": "0",
            },
        )
        if result.returncode == 0:
            return Path(os.fsdecode(result.stdout.removesuffix(b"\n")))
        outside = any(
            line.startswith(
                (
                    b"fatal: not a git repository",
                    b"fatal: this operation must be run in a work tree",
                ),
            )
            for line in result.stderr.splitlines()
        )
        if option != "--show-toplevel" or not outside:
            git_unknown = True
        return None

    root = git_path("--show-toplevel")
    is_dotfiles = False
    if root:
        # Compare Git directories so linked worktrees of this checkout also match.
        common = git_path("--git-common-dir")
        is_dotfiles = common is not None and common == git_path(
            "--git-common-dir",
            ROOT,
        )

    origins = _tool_origins(home)
    if summary:
        worktree = "none" if root is None else "other"
        if is_dotfiles:
            worktree = "dotfiles"
        if git_unknown:
            worktree = "unknown"
        _write_summary(worktree, {name: source for name, _, source in origins})
        return
    repo = {"root": display(root) if root else None, "is_dotfiles": is_dotfiles}
    tools = {
        name: {"path": display(path) if path else None, "source": source}
        for name, path, source in origins
    }
    sys.stdout.write(
        json.dumps(
            {"repo": repo, "tools": tools, "shell_state": "use dotfiles-shell-context"},
            ensure_ascii=True,
            indent=2,
        )
        + "\n",
    )
