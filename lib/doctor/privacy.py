# Copyright (c) 2026 frank30941
"""Verify the public PII policy, detector and hook configuration."""

import os
import re
import runpy
import stat
import tomllib
from collections.abc import Callable
from hashlib import file_digest
from pathlib import Path


def _check_hook_locations(root: Path, report: Callable) -> None:
    # Check metadata only. Never follow external hook links or open Git config.
    hooks = root / ".git/hooks"
    try:
        if (
            (root / ".git").is_symlink()
            or not (root / ".git").is_dir()
            or hooks.is_symlink()
        ):
            report(
                "UNKNOWN",
                "PII hooks",
                "default Git hooks directory unavailable or redirected",
            )
            return
        for name in ("pre-commit", "commit-msg", "pre-push"):
            path = hooks / name
            label = f"PII default {name}"
            try:
                info = path.lstat()
            except FileNotFoundError:
                report("WARN", label, "not installed at default location")
                continue
            if stat.S_ISLNK(info.st_mode):
                if name == "pre-push" and path.readlink() in (
                    Path("../../bin/pre-push"),
                    root / "bin/pre-push",
                ):
                    target = root / "bin/pre-push"
                    if (
                        target.is_file()
                        and os.access(target, os.X_OK)
                        and target.resolve() == target
                    ):
                        report("PASS", label, "linked to repo entry")
                    else:
                        report("FAIL", label, "repo entry missing or broken")
                else:
                    report("UNKNOWN", label, "external link not inspected")
            elif not stat.S_ISREG(info.st_mode) or not os.access(path, os.X_OK):
                report("FAIL", label, "invalid or non-executable hook")
            else:
                report("UNKNOWN", label, "executable present; provider not verified")
        report(
            "UNKNOWN",
            "PII hooks",
            "effective hooksPath and runtime behavior not verified",
        )
    except OSError:
        report("UNKNOWN", "PII hooks", "default hook metadata unavailable")


def _regular(path: Path) -> Path:
    if path.resolve() != path:
        raise ValueError
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or not info.st_size:
        raise ValueError
    return path


def _source(path: Path) -> None:
    if not _regular(path).read_bytes().strip():
        raise ValueError


def _verify_digest(root: Path, path: Path, source: str, name: str) -> None:
    # Extract public digest constants without importing the scanners.
    matches = re.finditer(
        rf"""^{name} = (['"])([0-9a-f]{{64}})\1$""",
        _regular(root / source).read_text(),
        re.MULTILINE,
    )
    with _regular(path).open("rb") as stream:
        digests = [match[2] for match in matches]
        if digests != [file_digest(stream, "sha256").hexdigest()]:
            raise ValueError


def _check_binary(root: Path, home: Path, report: Callable) -> None:
    pin = _regular(root / "config/mise/gitleaks/mise.toml")
    version = tomllib.loads(pin.read_text())["tools"]["github:gitleaks/gitleaks"][
        "version"
    ]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError
    tool = (
        home
        / ".local/share/dotfiles/mise-gitleaks/installs"
        / "github-gitleaks-gitleaks"
        / version
        / "gitleaks"
    )
    if tool.resolve() != tool:
        raise ValueError
    try:
        tool.lstat()
    except FileNotFoundError:
        report("WARN", "PII Gitleaks", "pinned binary not installed")
        return
    _source(root / "lib/gitleaks.py")
    _verify_digest(root, tool, "lib/checked_process.py", "BINARY_SHA256")
    if not os.access(tool, os.X_OK):
        raise ValueError
    report("PASS", "PII Gitleaks", "pinned binary hash and executable mode match")


def _validate_local_hook(lines: list[str], command: str, stage: str) -> None:
    # Only the reviewed single-line fields may control these local hooks.
    fields = {}
    for line in lines:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.fullmatch(r"        ([a-z_]+): (.+)", line)
        if not match or match[1] in fields:
            raise ValueError
        fields[match[1]] = match[2]
    fields.pop("name", None)
    fields.setdefault("stages", "[pre-commit]")
    fields.setdefault("pass_filenames", "true")
    if fields != {
        "entry": command,
        "language": "system",
        "always_run": "true",
        "stages": f"[{stage}]",
        "pass_filenames": "false" if stage == "pre-commit" else "true",
    }:
        raise ValueError


def _validate_push(push: Path) -> None:
    # Verify the executable prefix, not an isolated line after a possible early exit.
    lines = push.read_text().splitlines()
    prefix = 'print -rn -- "$updates" | python3 -IB bin/dotfiles'
    expected = [
        "set -eu",
        "setopt pipefail extendedglob",
        "updates=''",
        "if IFS= read -r -d '' updates; then",
        "exit 2",
        "fi",
        f"{prefix} pii push --private-if-present",
    ]
    active = [
        line.partition(" #")[0].strip()
        for line in lines[1:]
        if line.strip() and not line.lstrip().startswith("#")
    ]
    if (
        not os.access(push, os.X_OK)
        or lines[:1] != ["#!/bin/zsh -f"]
        or active[: len(expected)] != expected
    ):
        raise ValueError


def _validate_hooks(root: Path) -> None:
    for name in (
        "dotfiles",
        "dotfiles-pii",
        "dotfiles-secrets",
        "check-public-commit",
        "check-supply-chain",
    ):
        _source(root / "bin" / name)
    for name in (
        "pii/push.py",
        "public_skills.py",
        "public_identity.py",
        "git_records.py",
        "gitleaks.py",
        "git_commands.py",
        "tool_versions.py",
        "checked_process.py",
        "darwin.py",
    ):
        _source(root / "lib" / name)
    # Match the repo's local hook layout, without loading a YAML implementation.
    source = _regular(root / ".pre-commit-config.yaml").read_text()
    blocks = re.split(r"^      - id: ", source, flags=re.MULTILINE)
    defaults = re.findall(r"^default_stages:.*$", source, re.MULTILINE)
    if (
        defaults != ["default_stages: [pre-commit]"]
        or "repos:\n  - repo: local\n    hooks:\n" not in blocks[0]
    ):
        raise ValueError
    for hook, command, stage in (
        (
            "pii-staged",
            "python3 -IB bin/dotfiles pii staged --private-if-present",
            "pre-commit",
        ),
        (
            "pii-message",
            "python3 -IB bin/dotfiles pii message --private-if-present",
            "commit-msg",
        ),
        ("supply-chain-policy", "python3 -B bin/check-supply-chain", "pre-commit"),
    ):
        matches = [b.splitlines()[1:] for b in blocks[1:] if b.startswith(f"{hook}\n")]
        if len(matches) != 1:
            raise ValueError
        _validate_local_hook(matches[0], command, stage)
    _validate_push(_regular(root / "bin/pre-push"))


def check_pii(root: Path, home: Path, report: Callable) -> None:
    """Verify the local privacy checks without scanning user data."""

    def check(name: str, operation: Callable) -> None:
        try:
            operation()
        except (FileNotFoundError, ValueError, KeyError, TypeError, SyntaxError):
            report(
                "FAIL",
                name,
                "required source or entry missing, redirected or invalid",
            )
        except (OSError, RuntimeError):
            report("UNKNOWN", name, "could not inspect entry")
        else:
            report("PASS", name, "static check passed")

    def policy() -> None:
        module = _regular(root / "lib/pii/policy.py")
        runpy.run_path(str(module))["load_policy"](root, home, private=False)

    def detector() -> None:
        _source(root / "lib/pii/detect.py")
        _verify_digest(
            root,
            root / "config/privacy/gitleaks-pii.toml",
            "lib/checked_process.py",
            "CONFIG_SHA256",
        )

    check("PII policy", policy)
    check("PII detector", detector)
    check("PII hook declarations", lambda: _validate_hooks(root))
    try:
        _check_binary(root, home, report)
    except (ValueError, KeyError, TypeError, FileNotFoundError):
        report("FAIL", "PII Gitleaks", "invalid pin or damaged installation")
    except (OSError, RuntimeError):
        report("UNKNOWN", "PII Gitleaks", "could not inspect pinned binary")

    _check_hook_locations(root, report)
