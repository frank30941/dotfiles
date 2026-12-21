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


def _checkout_file(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        msg = f"Expected a file inside the checkout: {relative}"
        raise AssertionError(msg)
    return path


def _runtime_pins(root: Path) -> dict[str, str]:
    """Read explicit pins without importing Python from the inspected checkout."""
    path = _checkout_file(root, "lib/gitnexus/runtime.py")
    required = {"NODE_VERSION", "GITNEXUS_VERSION"}
    pins = {}
    for statement in ast.parse(path.read_bytes(), filename=str(path)).body:
        if not isinstance(statement, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            continue
        targets = (
            statement.targets
            if isinstance(statement, ast.Assign)
            else [statement.target]
        )
        for target in targets:
            if not isinstance(target, ast.Name) or target.id not in required:
                continue
            value = statement.value
            if (
                target.id in pins
                or isinstance(statement, ast.AugAssign)
                or len(targets) != 1
                or not isinstance(value, ast.Constant)
                or not isinstance(value.value, str)
            ):
                msg = f"GitNexus requires one string literal for {target.id}"
                raise AssertionError(msg)
            pins[target.id] = value.value
    if pins.keys() != required:
        msg = "Missing GitNexus runtime version"
        raise AssertionError(msg)
    return pins


def check_repo(root: Path, alint_version: str | None = None) -> None:
    """Validate declarations in this checkout without consulting the host."""
    root = root.resolve()

    def read(name: str) -> dict:
        return tomllib.loads(_checkout_file(root, f"config/mise/{name}").read_text())

    config = read("config.toml")
    tools = read("development-tools.toml")["tools"]
    retained = read("retained-cli.toml")
    if tools["node"] != retained["current_corepack"]["node_version"]:
        msg = "retained Corepack inventory must match the declared Node version"
        raise AssertionError(msg)
    runtime = _runtime_pins(root)
    if tools["node"] != runtime["NODE_VERSION"]:
        msg = "GitNexus updater must match the declared Node version"
        raise AssertionError(msg)
    if tools.get("npm:gitnexus") != runtime["GITNEXUS_VERSION"]:
        msg = "GitNexus command policy must match the declared CLI version"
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
