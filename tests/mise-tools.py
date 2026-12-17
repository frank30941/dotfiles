from pathlib import Path
import tomllib
h=Path.home();r=h/".dotfiles"
assert (h/".config/mise/config.toml").resolve() == r/"mise/config.toml"
local=tomllib.loads((r/"mise/config.toml").read_text())
assert not (h/".tool-versions").exists()
assert [Path(path).expanduser() for path in local["include"]] == [r/"mise/development-tools.toml"]
c=tomllib.loads((r/"mise/development-tools.toml").read_text())
retained = tomllib.loads((r/"mise/retained-cli.toml").read_text())
assert c["tools"].get("node") == retained["current_corepack"]["node_version"], (
    "retained Corepack inventory must match the declared Node version"
)
assert c["tools"]["skaffold"] == "2.12.0"
assert c["tools"].get("uv") == "0.13.7", "uv must be pinned by mise"
assert c["tools"].get("pnpm") == "10.34.10" and c["tool_alias"]["pnpm"]["backend"] == "npm:pnpm", "pnpm must use caller Node"
assert not set(local.get("settings",{}).get("shims",{}).get("exclude",[])) & {"uv","uvx","pnpm","pnpx"}
for n in ("uv","uvx","pnpm","pnpx"):
 assert not (h/".local/bin"/n).exists(), f"old local wrapper shadows mise: {n}"
 assert (h/".local/share/mise/shims"/n).exists(), f"missing shim: {n}"
assert 'uv' not in (r/"nix/home.nix").read_text(), "HM still owns uv"
print("PASS: mise versions, shim eligibility, no local shadow, no HM ownership")
