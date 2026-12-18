# Copyright (c) 2026 frank30941
"""Compare active mise declarations with the retained tool inventory."""

import sys
import tomllib
from pathlib import Path

h = Path.home()
r = h / ".dotfiles"
if (h / ".config/mise/config.toml").resolve() != r / "mise/config.toml":
    msg = "Global mise configuration points to the wrong file"
    raise AssertionError(msg)
local = tomllib.loads((r / "mise/config.toml").read_text())
if (h / ".tool-versions").exists():
    msg = "A legacy tool version file overrides mise"
    raise AssertionError(msg)
if [Path(path).expanduser() for path in local["include"]] != [
    r / "mise/development-tools.toml",
]:
    msg = "Unexpected mise include paths"
    raise AssertionError(msg)
c = tomllib.loads((r / "mise/development-tools.toml").read_text())
retained = tomllib.loads((r / "mise/retained-cli.toml").read_text())
if c["tools"].get("node") != retained["current_corepack"]["node_version"]:
    msg = "retained Corepack inventory must match the declared Node version"
    raise AssertionError(msg)
if c["tools"]["skaffold"] != "2.12.0":
    msg = "Skaffold version mismatch"
    raise AssertionError(msg)
if c["tools"].get("uv") != "0.13.7":
    msg = "uv must be pinned by mise"
    raise AssertionError(msg)
if not (
    c["tools"].get("pnpm") == "10.34.10"
    and c["tool_alias"]["pnpm"]["backend"] == "npm:pnpm"
):
    msg = "pnpm must use caller Node"
    raise AssertionError(msg)
if set(local.get("settings", {}).get("shims", {}).get("exclude", [])) & {
    "uv",
    "uvx",
    "pnpm",
    "pnpx",
}:
    msg = "Required mise shims are excluded"
    raise AssertionError(msg)
for n in ("uv", "uvx", "pnpm", "pnpx"):
    if (h / ".local/bin" / n).exists():
        msg = f"old local wrapper shadows mise: {n}"
        raise AssertionError(msg)
    if not ((h / ".local/share/mise/shims" / n).exists()):
        msg = f"missing shim: {n}"
        raise AssertionError(msg)
if not ("uv" not in (r / "nix/home.nix").read_text()):
    msg = "HM still owns uv"
    raise AssertionError(msg)
sys.stdout.write(
    "PASS: mise versions, shim eligibility, no local shadow, no HM ownership" + "\n",
)
