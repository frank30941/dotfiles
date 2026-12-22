# Copyright (c) 2026 frank30941
"""Evaluate the real Darwin configuration without activating or installing tools."""

import json
import re
import runpy
import shlex
import sys
from pathlib import Path

check_output = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fixture_process.py"),
)["check_output"]

ROOT = Path(__file__).resolve().parents[2]
manager = runpy.run_path(str(ROOT / "lib/darwin.py"))
EXPRESSION = """c: {
    inherit (c.homebrew) enable brewfile taps masApps;
    inherit (c.homebrew)
        enableBashIntegration enableZshIntegration enableFishIntegration;
    inherit (c.homebrew.onActivation) autoUpdate upgrade cleanup extraEnv;
    nixEnabled = c.nix.enable;
    pamEnabled = c.security.pam.services.sudo_local.enable;
    caCertsEnabled = c.security.pki.installCACerts;
    hostKeys = c.services.openssh.hostKeys;
    sshEnabled = c.services.openssh.enable;
    managedEtc = builtins.attrNames (builtins.removeAttrs c.environment.etc
        (builtins.filter (n: !c.environment.etc.${n}.enable)
            (builtins.attrNames c.environment.etc)));
    bashEnabled = c.programs.bash.enable;
    zshEnabled = c.programs.zsh.enable;
    primaryUser = c.system.primaryUser;
    markers = builtins.filter (n: builtins.match "DOTFILES_TEST_.*" n != null)
        (builtins.attrNames c.environment.variables);
    hmIntegrated = c ? home-manager;
    packages = map (p: p.pname or p.name) c.environment.systemPackages;
    omlx = c.launchd.user.agents.dotfiles-omlx.serviceConfig.ProgramArguments;
    diskWatch = c.launchd.user.agents.dotfiles-disk-watch.serviceConfig;
}"""


def evaluate(source: Path) -> dict:
    """Evaluate the selected Nix expression for a synthetic account."""
    return json.loads(
        check_output(
            [
                manager["NIX"],
                "eval",
                "--offline",
                "--json",
                "--no-update-lock-file",
                "--no-write-lock-file",
                f"path:{source}#darwinConfigurations.local.config",
                "--apply",
                EXPRESSION,
            ],
            text=True,
        ),
    )


def check_account(source: Path, account: dict) -> dict:
    """Verify the evaluated configuration for a synthetic account."""
    config = evaluate(source)
    if config["primaryUser"] != account["username"]:
        msg = "Darwin primary user mismatch"
        raise AssertionError(msg)
    args = config["omlx"]
    base = account["homeDirectory"] + "/.omlx"
    if not (
        f"OMLX_BASE_PATH={base}" in args and f"OMLX_MODEL_DIR={base}/models" in args
    ):
        msg = "Unexpected oMLX storage paths"
        raise AssertionError(msg)
    if args[-1] != account["homeDirectory"] + "/Applications/oMLX.app":
        msg = "Unexpected oMLX application path"
        raise AssertionError(msg)
    guard = shlex.split(args[2])
    if guard[3] != account["username"]:
        msg = "Wrong oMLX guard user"
        raise AssertionError(msg)
    if guard[7] != base + "/models/Qwen3.8-27B-4bit/config.json":
        msg = "Unexpected oMLX model configuration"
        raise AssertionError(msg)
    if not (guard[11] == args[-1] and guard[-2:] == ["exec", "$@"]):
        msg = "Invalid oMLX launch arguments"
        raise AssertionError(msg)
    return config


def check_modules(source: Path, account: dict, baseline: dict) -> None:
    """Probe the three module paths only in the disposable flake."""
    modules = {
        "hosts/darwin.nix": "DOTFILES_TEST_HOST",
        "modules/darwin/homebrew.nix": "DOTFILES_TEST_BREW",
        "modules/darwin/disk-watch.nix": "DOTFILES_TEST_WATCH",
    }
    for name, marker in modules.items():
        path = source / name
        original = path.read_text()
        path.write_text(
            "{ ... }: {\n"
            f"  imports = [ (\n{original}\n) ];\n"
            f'  environment.variables.{marker} = "present";\n'
            "}\n",
        )
    config = check_account(source, account)
    for name, marker in modules.items():
        if marker in baseline["markers"] or marker not in config["markers"]:
            msg = f"Darwin configuration did not load {name}"
            raise AssertionError(msg)


with manager["nix_source"]() as source:
    c = check_account(source, manager["local_account"]())
    other = {
        "username": "fixture-user",
        "homeDirectory": "/Volumes/Test Drive/User's Home",
    }
    (source / "account.json").write_text(json.dumps(other))
    check_account(source, other)
    script = "# synthetic collector for evaluation only\n"
    (source / "modules/darwin/disk-watch.pl").write_text(script)
    baseline = evaluate(source)
    job = baseline["diskWatch"]
    if job["ProgramArguments"] != ["/usr/bin/perl", "-e", script]:
        msg = "Disk monitor did not follow the staged collector"
        raise AssertionError(msg)
    check_modules(source, other, baseline)
sys.stdout.write(
    "PASS: Darwin account, module and collector dependencies\n",
)
manifest = json.loads(
    check_output(
        [
            "/nix/var/nix/profiles/default/bin/nix-instantiate",
            "--eval",
            "--strict",
            "--json",
            str(ROOT / "nix/homebrew-manifest.nix"),
        ],
        text=True,
    ),
)
entries = [
    line.strip()
    for line in c["brewfile"].splitlines()
    if line.strip() and not line.lstrip().startswith("#")
]
expected = [f'brew "{name}"' for name in manifest["system"] + manifest["bootstrap"]]
expected += [f'cask "{name}"' for name in manifest["casks"]]
for entry in manifest["external"]:
    expected += [
        f'tap "{entry["tap"]}", "{entry["url"]}"',
        f'brew "{entry["tap"]}/{entry["formula"]}"',
    ]
if sorted(entries) != sorted(expected):
    msg = entries
    raise AssertionError(msg)
if not (c["enable"]):
    msg = "Homebrew module disabled"
    raise AssertionError(msg)
if c["nixEnabled"] or c["hmIntegrated"]:
    msg = "Unexpected Nix or Home Manager integration"
    raise AssertionError(msg)
if not (not c["pamEnabled"] and (not c["caCertsEnabled"]) and (not c["hostKeys"])):
    msg = "Unexpected system authentication changes"
    raise AssertionError(msg)
if c["sshEnabled"] is not None:
    msg = "SSH settings must remain unmanaged"
    raise AssertionError(msg)
if c["managedEtc"] != ["terminfo"]:
    msg = c["managedEtc"]
    raise AssertionError(msg)
if not (not c["autoUpdate"] and (not c["upgrade"]) and (c["cleanup"] == "none")):
    msg = "Unsafe Homebrew activation settings"
    raise AssertionError(msg)
if not (len(c["taps"]) == len(manifest["external"]) and (not c["masApps"])):
    msg = "Unexpected Homebrew tap declarations"
    raise AssertionError(msg)
for key in (
    "enableBashIntegration",
    "enableZshIntegration",
    "enableFishIntegration",
    "bashEnabled",
    "zshEnabled",
):
    if c[key]:
        msg = key
        raise AssertionError(msg)
for key in (
    "HOMEBREW_NO_ANALYTICS",
    "HOMEBREW_NO_INSTALL_CLEANUP",
    "HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK",
):
    if c["extraEnv"][key] != "1":
        msg = key
        raise AssertionError(msg)
if any(re.match("^(nodejs|go|uv|pnpm)(-|$)", p) for p in c["packages"]):
    msg = c["packages"]
    raise AssertionError(msg)
sys.stdout.write(
    f"PASS: Darwin Brewfile matches all {len(expected)} declared entries; "
    "no upgrade, cleanup, extra taps or Nix daemon management"
    "\n",
)
job = c["diskWatch"]
if job["Label"] != "org.nixos.dotfiles-disk-watch":
    msg = "Unexpected disk monitor label"
    raise AssertionError(msg)
if job["ProgramArguments"] != [
    "/usr/bin/perl",
    "-e",
    (ROOT / "nix/modules/darwin/disk-watch.pl").read_bytes().decode(),
]:
    msg = "Disk monitor command differs from the reviewed source"
    raise AssertionError(msg)
if {
    key: value
    for key, value in job["StartCalendarInterval"].items()
    if value is not None
} != {"Weekday": 1, "Hour": 10, "Minute": 0}:
    msg = "Unexpected disk monitor schedule"
    raise AssertionError(msg)
if job["ProcessType"] != "Background":
    msg = "Disk monitor must run in the background"
    raise AssertionError(msg)
if not (not job.get("RunAtLoad") and (not job.get("KeepAlive"))):
    msg = "Disk monitor should run only on schedule"
    raise AssertionError(msg)
sys.stdout.write(
    "PASS: Darwin declares the weekly background "
    "disk-watch LaunchAgent with the repo collector"
    "\n",
)
