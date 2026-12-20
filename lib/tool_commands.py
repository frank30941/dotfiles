# Copyright (c) 2026 frank30941
"""Allow only the tool invocations constructed by dotfiles host commands."""

import os
import re
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NIX = "/nix/var/nix/profiles/default/bin/nix"
HOME = "homeConfigurations.local.activationPackage"
DARWIN = "darwinConfigurations.local.system"
OUTPUTS = {
    ("build", "--offline", "--no-link", "--print-out-paths"): {HOME},
    ("build", "--dry-run", "--no-link"): {HOME, DARWIN},
    ("build", "--no-link", "--print-out-paths"): {HOME, DARWIN},
    ("eval", "--raw"): {"darwinConfigurations.local.config.homebrew.brewfile"},
}
ACTIVATE = re.compile(
    r"/nix/store/[0-9abcdfghijklmnpqrsvwxyz]{32}-home-manager-generation/activate",
)


def _nix(args: list[str]) -> bool:
    match args:
        case [*flags, "--no-update-lock-file", "--no-write-lock-file", ref]:
            source, _, target = ref.partition("#")
            prefix = f"path:{Path(tempfile.gettempdir()).resolve()}/dotfiles-nix-"
            return (
                target in OUTPUTS.get(tuple(flags), set())
                and source.startswith(prefix)
                and bool(re.fullmatch("[a-z0-9_]+", source.removeprefix(prefix)))
            )
        case _:
            return False


def _brew(args: list[str]) -> bool:
    match args:
        case ["bundle", "check" | "install", "--no-upgrade", option]:
            prefix = f"--file={tempfile.gettempdir()}/dotfiles-homebrew-"
            return option.startswith(prefix) and bool(
                re.fullmatch("[a-z0-9_]+/Brewfile", option.removeprefix(prefix)),
            )
        case _:
            return False


def _skills(args: list[str]) -> bool:
    if args == ["--version"]:
        return True
    prefix = ["--skills-root", str(ROOT / "agent-config/skills")]
    if args[:2] != prefix:
        return False
    args = args[2:]
    if args in (
        ["agents", "list", "--json"],
        [
            "agents",
            "add-custom",
            "public-shared",
            "--path",
            str(Path.home().resolve() / ".agents/skills"),
            "--json",
        ],
    ):
        return True
    if args[-1:] == ["--dry-run"]:
        args = args[:-1]
    if args[-1:] == ["--json"]:
        args = args[:-1]
    if args[-4:] == ["--agent", "codex", "--agent", "pi"]:
        args = args[:-4]
    elif args[-2:] == ["--agent", "public-shared"]:
        args = args[:-2]
    else:
        return False
    match args:
        case ["skills", "deploy" | "undeploy", *names]:
            return (
                bool(names)
                and len(set(names)) == len(names)
                and all(
                    re.fullmatch("[a-z0-9]+(?:-[a-z0-9]+)*", name) for name in names
                )
            )
        case _:
            return False


def _allowed(executable: str, args: list[str]) -> bool:
    if executable == NIX:
        return _nix(args)
    if executable == NIX + "-instantiate":
        return args == [
            "--eval",
            "--strict",
            "--json",
            str(ROOT / "nix/homebrew-manifest.nix"),
        ]
    if executable == "/bin/launchctl":
        return args == ["print", f"gui/{os.getuid()}/org.nixos.dotfiles-disk-watch"]
    if executable == "/opt/homebrew/bin/brew":
        return _brew(args)
    if executable == str(Path.home().resolve() / ".local/bin/skills-manager-cli"):
        return _skills(args)
    return not args and bool(ACTIVATE.fullmatch(executable))


def validate_command(argv: list[str]) -> None:
    """Reject any executable or arguments outside reviewed command forms."""
    if not (
        argv
        and all(isinstance(arg, str) for arg in argv)
        and _allowed(argv[0], argv[1:])
    ):
        msg = "Unsupported tool command"
        raise ValueError(msg)
