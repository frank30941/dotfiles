# Copyright (c) 2026 frank30941
"""Check the host tool command policy using synthetic vectors only."""

import runpy
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from hamcrest import assert_that, equal_to

ROOT = Path(__file__).resolve().parents[1]
validate = runpy.run_path(str(ROOT / "lib/tool_commands.py"))["validate_command"]
NIX = "/nix/var/nix/profiles/default/bin/nix"
BREW = "/opt/homebrew/bin/brew"
CLI = "/fixture/home/.local/bin/skills-manager-cli"
SKILLS = ["--skills-root", str(ROOT / "agent-config/skills"), "skills", "deploy"]
SHARED = ["--agent", "public-shared"]
EXTERNAL = SKILLS[:2]
REGISTER = [*EXTERNAL, "agents", "add-custom", "public-shared", "--path"]
AGENTS = ["--agent", "codex", "--agent", "pi"]
LOCKS = ["--no-update-lock-file", "--no-write-lock-file"]
SOURCE = "path:/fixture/work space/dotfiles-nix-abcde123#"
HOME = "homeConfigurations.local.activationPackage"
DARWIN = "darwinConfigurations.local.system"
BREWFILE = "--file=/fixture/work space/dotfiles-homebrew-abcde123/Brewfile"
ACTIVATE = "/nix/store/" + "a" * 32 + "-home-manager-generation/activate"


@pytest.fixture(autouse=True)
def synthetic_host() -> None:
    """Replace the home, temporary root and UID without consulting the host."""
    with (
        patch("os.getuid", return_value=501),
        patch("tempfile.gettempdir", return_value="/fixture/work space"),
        patch.object(Path, "home", return_value=Path("/fixture/home")),
    ):
        yield


@pytest.mark.parametrize(
    "argv",
    [
        [
            NIX,
            "build",
            "--offline",
            "--no-link",
            "--print-out-paths",
            *LOCKS,
            SOURCE + HOME,
        ],
        *(
            [NIX, "build", *flags, *LOCKS, SOURCE + target]
            for flags in (
                ["--dry-run", "--no-link"],
                ["--no-link", "--print-out-paths"],
            )
            for target in (HOME, DARWIN)
        ),
        [
            NIX,
            "eval",
            "--raw",
            *LOCKS,
            SOURCE + "darwinConfigurations.local.config.homebrew.brewfile",
        ],
        [
            NIX + "-instantiate",
            "--eval",
            "--strict",
            "--json",
            str(ROOT / "nix/homebrew-manifest.nix"),
        ],
        [ACTIVATE],
        [BREW, "bundle", "check", "--no-upgrade", BREWFILE],
        [BREW, "bundle", "install", "--no-upgrade", BREWFILE],
        ["/bin/launchctl", "print", "gui/501/org.nixos.dotfiles-disk-watch"],
        [CLI, "--version"],
        [CLI, *EXTERNAL, "agents", "list", "--json"],
        [CLI, *REGISTER, "/fixture/home/.agents/skills", "--json"],
        [CLI, *SKILLS, "demo", *SHARED, "--json", "--dry-run"],
        [CLI, *SKILLS, "demo", *SHARED, "--json"],
        [CLI, *EXTERNAL, "skills", "undeploy", "demo", *AGENTS, "--json", "--dry-run"],
        [CLI, *EXTERNAL, "skills", "undeploy", "demo", *SHARED, "--json"],
        [CLI, *SKILLS, "demo", "next-2", *AGENTS],
        [CLI, *SKILLS, "demo", *AGENTS, "--dry-run"],
    ],
)
def test_permitted_commands(argv: list[str]) -> None:
    """Accept all production command forms."""
    validate(argv)


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["brew"],
        ["/bin/sh"],
        [
            NIX,
            "build",
            "--offline",
            "--no-link",
            "--print-out-paths",
            *LOCKS,
            SOURCE + DARWIN,
        ],
        [NIX, "build", "--dry-run", "--no-link", SOURCE + HOME],
        [NIX, "build", "--impure", "--no-link", *LOCKS, SOURCE + HOME],
        [NIX, "build", "--dry-run", "--no-link", *LOCKS, SOURCE + "other"],
        [
            NIX,
            "build",
            "--dry-run",
            "--no-link",
            *LOCKS,
            SOURCE.replace("abcde123", "../abcde123") + HOME,
        ],
        [NIX + "-instantiate", "--eval", "--strict", "--json", "/other/manifest.nix"],
        [ACTIVATE, "--extra"],
        [ACTIVATE.replace("generation", "unknown")],
        [ACTIVATE.replace("a" * 32, "..")],
        [BREW, "bundle", "cleanup", "--no-upgrade", BREWFILE],
        [BREW, "bundle", "install", BREWFILE],
        [BREW, "bundle", "check", "--no-upgrade", BREWFILE + "/../other"],
        [
            BREW,
            "bundle",
            "check",
            "--no-upgrade",
            BREWFILE.replace("work space", "other"),
        ],
        ["/bin/launchctl", "print", "gui/502/org.nixos.dotfiles-disk-watch"],
        ["/bin/launchctl", "kickstart", "gui/501/org.nixos.dotfiles-disk-watch"],
        [CLI.replace("home", "other"), "--version"],
        [CLI, *REGISTER, "/fixture/home/.codex/skills", "--json"],
        [CLI, "agents", "list", "--json"],
        [CLI, *EXTERNAL, "agents", "disable", "public-shared"],
        [CLI, *EXTERNAL, "skills", "undeploy", "--all", *SHARED, "--json"],
        [CLI, *EXTERNAL, "skills", "undeploy", "demo", "--agent", "codex", "--json"],
        [CLI, *SKILLS, "demo", *AGENTS, *SHARED, "--json"],
        [CLI, *SKILLS, "demo", *SHARED, "--force"],
        [CLI, *SKILLS, *AGENTS],
        [CLI, *SKILLS, "demo", "demo", *AGENTS],
        [CLI, *SKILLS, "--all", *AGENTS],
        [CLI, *SKILLS, "../demo", *AGENTS],
        [CLI, *SKILLS, "demo", *AGENTS, "--force"],
        [CLI, *SKILLS, "demo", "--agent", "other"],
        [CLI, *SKILLS, "demo\x00", *AGENTS],
    ],
)
def test_rejected_commands(argv: list[str]) -> None:
    """Reject path substitutions and option injection without disclosing arguments."""
    with pytest.raises(ValueError, match=r"^Unsupported tool command$"):
        validate(argv)


_MANIFEST = [
    NIX + "-instantiate",
    "--eval",
    "--strict",
    "--json",
    "nix/homebrew-manifest.nix",
]
_ABSOLUTE = [*_MANIFEST[:-1], str(ROOT / _MANIFEST[-1])]


@pytest.mark.parametrize(
    "module",
    ["lib/checked_process.py", "tests/fixture_process.py"],
)
def test_fixed_manifest_command(module: str) -> None:
    """Resolve the reviewed manifest relative to the trusted checkout."""
    run = runpy.run_path(str(ROOT / module))["run_process"]
    completed = subprocess.CompletedProcess(_MANIFEST, 0, stdout='{"system": []}')
    with patch("subprocess.run", return_value=completed) as backend:
        result = run(_ABSOLUTE, check=True, capture_output=True, text=True)
        backend.assert_called_once_with(
            _MANIFEST,
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=True,
            shell=False,
        )
    assert_that(result.args, equal_to(_ABSOLUTE))
    assert_that(result.stdout, equal_to('{"system": []}'))


def test_manifest_diagnostic() -> None:
    """Keep the original failure status, diagnostics and absolute command."""
    load = runpy.run_path(str(ROOT / "bin/dotfiles-homebrew"))["load_manifest"]
    failure = subprocess.CalledProcessError(1, _MANIFEST, stderr="invalid manifest")
    with (
        patch("subprocess.run", side_effect=failure),
        pytest.raises(subprocess.CalledProcessError) as raised,
    ):
        load()
    assert_that(raised.value.cmd, equal_to(_ABSOLUTE))
    assert_that(raised.value.returncode, equal_to(1))
    assert_that(raised.value.stderr, equal_to("invalid manifest"))
