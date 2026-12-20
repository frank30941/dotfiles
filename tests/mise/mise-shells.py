# Copyright (c) 2026 frank30941
"""Controlled shell integration; does not load private .zshrc or install packages."""

import os
import runpy
import sys
import tempfile
from pathlib import Path

process_api = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fixture_process.py"),
)
run_process = process_api["run_process"]
check_output = process_api["check_output"]

h = Path.home()
root = h / ".dotfiles"


def check(flags: str, code: str, cwd: Path, expected: list[str]) -> str:
    """Verify the command result against the expected outcome."""
    p = run_process(
        ["/bin/zsh", flags, code],
        check=False,
        cwd=cwd,
        text=True,
        capture_output=True,
        env={
            **os.environ,
            "MISE_TRUSTED_CONFIG_PATHS": str(cwd),
            "MISE_AUTO_INSTALL": "0",
        },
    )
    if p.returncode != 0:
        msg = (flags, p.stderr, p.stdout)
        raise AssertionError(msg)
    for fragment in expected:
        if fragment not in p.stdout:
            msg = (flags, fragment, p.stdout)
            raise AssertionError(msg)
    if not ("/nix/store/" not in p.stdout):
        msg = p.stdout
        raise AssertionError(msg)
    return p.stdout


modes = {
    "-c": "",
    "-lc": "",
    "-fic": f"source {root}/shell/zshenv; source {root}/shell/mise-interactive.zsh; ",
}
cmd = "command -v uv uvx pnpm pnpx; uv --version; uvx --version; pnpm --version"
for flags, setup in modes.items():
    check(flags, setup + cmd, h, ["uv 0.14.0", "uvx 0.14.0", "12.30.1"])
sys.stdout.write(
    "PASS: global versions and four executable paths in "
    "noninteractive/login/controlled interactive shells"
    "\n",
)
with tempfile.TemporaryDirectory(prefix="dotfiles-mise-test-") as d:
    p = Path(d)
    (p / "mise.toml").write_text('[tools]\nuv = "0.12.1"\npnpm = "10.33.2"\n')
    for flags, setup in modes.items():
        check(flags, setup + cmd, p, ["uv 0.12.1", "uvx 0.12.1", "10.33.2"])
    sys.stdout.write(
        "PASS: project overrides for uv/uvx/pnpm across all three shell modes" + "\n",
    )
    # npm-backed pnpm must use the caller-selected Node, not an embedded executable.
    bindir = p / "bin"
    bindir.mkdir()
    n = bindir / "node"
    n.write_text('#!/bin/sh\nprintf "CALLER_NODE\\n"\n')
    n.chmod(0o755)
    for tool in ("pnpm", "pnpx"):
        binary = check_output(
            ["/opt/homebrew/bin/mise", "which", tool],
            cwd=h,
            text=True,
        ).strip()
        q = run_process(
            [binary, "--version"],
            check=False,
            text=True,
            capture_output=True,
            env={**os.environ, "PATH": str(bindir) + ":/usr/bin:/bin"},
        )
        if not (q.returncode == 0 and q.stdout.strip() == "CALLER_NODE"):
            msg = (tool, q.stdout, q.stderr)
            raise AssertionError(msg)
    sys.stdout.write(
        "PASS: pnpm/pnpx launchers use caller-selected Node (stubbed, offline)" + "\n",
    )
