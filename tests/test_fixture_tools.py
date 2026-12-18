# Copyright (c) 2026 frank30941
"""Verify fixture command boundaries without launching the tools."""

import runpy
import tempfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
validate = runpy.run_path(str(HERE / "fixture_tools.py"))["validate_command"]
TEMP = Path(tempfile.gettempdir()).resolve()
SSH = ["/usr/bin/ssh", "-G", "-F", str(TEMP / "git-identity-tests-abc/ssh.conf")]
VERSIONS = "command -v uv uvx pnpm pnpx; uv --version; uvx --version; pnpm --version"
NIX = [
    "/nix/var/nix/profiles/default/bin/nix",
    "eval",
    "--offline",
    "--json",
    "--no-update-lock-file",
    "--no-write-lock-file",
    f"path:{TEMP}/dotfiles-nix-abc#homeConfigurations.local.config",
    "--apply",
]
MISE = Path.home() / ".local/share/mise/installs"
INTERACTIVE = str(ROOT / "shell/mise-interactive.zsh")
SHELL = Path.home() / ".dotfiles/shell"
STARTUP = f"source {SHELL}/zshenv; source {SHELL}/mise-interactive.zsh; "
PATH_CHECK = f"\nset -eu\npath=()\nsource '{ROOT}/shell/managed-path.zsh'\n"


@pytest.mark.parametrize(
    "argv",
    [
        [*SSH, "personal"],
        [*SSH, "work"],
        ["/bin/zsh", "-c", VERSIONS],
        ["/bin/zsh", "-lc", VERSIONS],
        ["/bin/zsh", "-fic", STARTUP + VERSIONS],
        ["/bin/zsh", "-fic", PATH_CHECK],
        [
            str(MISE / "prek/0.5.10/prek-aarch64-apple-darwin/prek"),
            "install",
            "--hook-type",
            "pre-commit",
        ],
        [str(MISE / "prek/0.5.10/prek"), "install", "--hook-type", "commit-msg"],
        ["/bin/zsh", "-fic", 'source "$1"', "test", INTERACTIVE],
        [str(ROOT / "bin/mise-cli/node"), "a b", "", "--version"],
        [str(MISE / "pnpm/10.34.10/bin/pnpx"), "--version"],
        [*NIX, "c: { inherit (c.home) username homeDirectory; }"],
    ],
)
def test_fixture_forms(argv: list[str]) -> None:
    """Accept the isolated test tools with their prescribed options."""
    validate(argv)


@pytest.mark.parametrize(
    "argv",
    [
        [*SSH, "other"],
        [*SSH, "work", "echo"],
        ["/usr/bin/ssh", "-G", "-F", "/arbitrary", "personal"],
        ["/bin/zsh", "-c", "echo unexpected"],
        ["/bin/zsh", "-fic", PATH_CHECK.replace("managed-path", "other")],
        ["/bin/zsh", "-fic", PATH_CHECK + "echo extra"],
        ["/bin/zsh", "-fic", STARTUP + VERSIONS + " --extra"],
        ["/bin/zsh", "-lc", VERSIONS + "; unexpected"],
        ["/bin/zsh", "-fic", "SHADOW_EXECUTED", "test", INTERACTIVE],
        ["/bin/zsh", "-fc", 'source "$1"', "test", INTERACTIVE],
        [
            "/bin/zsh",
            "-fic",
            'source "$1"',
            "test",
            str(ROOT / "nix/modules/zsh/aliases.zsh"),
        ],
        ["/bin/zsh", "-fic", 'source "$1"', "test", "/untrusted"],
        ["/bin/zsh", "-fic", "source '/untrusted'"],
        [str(ROOT / "bin/mise-cli/pm"), "--version"],
        [str(ROOT / "bin/mise-cli/shims")],
        [str(ROOT / "bin/mise-cli/node"), "-e", "other"],
        [*NIX, "c: { }"],
        ["/opt/homebrew/bin/mise", "install", "node"],
        [str(MISE / "pnpm/10.34.10/bin/pnpm"), "install"],
    ],
)
def test_reject_unrelated_inputs(argv: list[str]) -> None:
    """Reject untrusted scripts, argument changes and unrelated source literals."""
    with pytest.raises(ValueError, match=r"^Unsupported fixture tool command$"):
        validate(argv)


@pytest.mark.parametrize("prefix", ["$", "/skill:"])
def test_fixture_skill_prompts(prefix: str) -> None:
    """Only the two exact fixture skill names may be requested explicitly."""
    prompt = runpy.run_path(str(HERE / "fixture_tools.py"))["_prompt"]
    for name in ("fixture-guides", "zh-tw-technical-writing"):
        if not prompt(prefix + name, prefix):
            pytest.fail("expected a registered fixture skill")
    for name in ("other", "fixture-guides-extra", "fixture-guides --extra", ""):
        if prompt(prefix + name, prefix):
            pytest.fail("unexpected fixture skill accepted")
