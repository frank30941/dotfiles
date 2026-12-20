# Copyright (c) 2026 frank30941
"""Check checkout declarations offline, then optionally verify the installed host."""

import argparse
import ast
import os
import runpy
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def check_repo(root: Path, alint_version: str | None = None) -> None:
    """Validate declarations in this checkout without consulting the host."""
    mise = root / "config/mise"
    config = tomllib.loads((mise / "config.toml").read_text())
    tools = tomllib.loads((mise / "development-tools.toml").read_text())["tools"]
    retained = tomllib.loads((mise / "retained-cli.toml").read_text())
    if tools["node"] != retained["current_corepack"]["node_version"]:
        msg = "retained Corepack inventory must match the declared Node version"
        raise AssertionError(msg)
    # Inspect the pinned path without importing the updater or its local settings.
    updater = root / "lib/gitnexus/updater.py"
    paths = []
    for statement in ast.parse(updater.read_text(), filename=str(updater)).body:
        match statement:
            case ast.Assign(targets=[ast.Name(id="NODE_BIN")], value=value):
                paths.append(ast.literal_eval(value))
    if paths != [f".local/share/mise/installs/node/{tools['node']}/bin"]:
        msg = "GitNexus updater must match the declared Node version"
        raise AssertionError(msg)
    if alint_version is not None:
        declared = tools["github:asamarts/alint"]["version"]
        if alint_version != declared:
            msg = "CI alint version must match the mise declaration"
            raise AssertionError(msg)
    # alint checks membership. Its JSONPath filter skips malformed containers.
    excluded = config.get("settings", {}).get("shims", {}).get("exclude", [])
    if not isinstance(excluded, list) or not all(
        isinstance(item, str) for item in excluded
    ):
        msg = "settings.shims.exclude must be an array of strings"
        raise AssertionError(msg)


def check_host(home: Path) -> None:
    """Verify the active global link, include and shims."""
    config = home / ".config/mise/config.toml"
    root = home / ".dotfiles"
    if config.resolve() != root / "config/mise/config.toml":
        msg = "Global mise configuration points to the wrong file"
        raise AssertionError(msg)
    if (home / ".tool-versions").exists():
        msg = "A legacy tool version file overrides mise"
        raise AssertionError(msg)
    local = tomllib.loads(config.read_text())
    if [Path(path).expanduser() for path in local["include"]] != [
        root / "config/mise/development-tools.toml",
    ]:
        msg = "Unexpected mise include paths"
        raise AssertionError(msg)
    mise_data_dir = runpy.run_path(str(ROOT / "lib/mise_paths.py"))["mise_data_dir"]
    data = mise_data_dir(home, os.environ)
    for name in ("uv", "uvx", "pnpm", "pnpx"):
        if (home / ".local/bin" / name).exists():
            msg = f"old local wrapper shadows mise: {name}"
            raise AssertionError(msg)
        if not (data / "shims" / name).exists():
            msg = f"missing shim: {name}"
            raise AssertionError(msg)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", action="store_true", help="skip host checks")
    parser.add_argument("--alint-version", help="expected alint release in CI")
    options = parser.parse_args()
    check_repo(ROOT, options.alint_version)
    sys.stdout.write("PASS: checkout mise declarations\n")
    if not options.repo:
        check_host(Path.home())
        sys.stdout.write("PASS: mise host links and shim layout\n")
