# Copyright (c) 2026 frank30941
"""Check Darwin sources, system generations and disk-watch registration."""

import os
import plistlib
import pwd
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from xml.parsers.expat import ExpatError

from lib.checked_process import run_process

MAX_PLIST_BYTES = 65536
DARWIN_STORE = Path("/nix/store")
DARWIN_CURRENT = Path("/run/current-system")
DARWIN_PROFILE = Path("/nix/var/nix/profiles/system")
DISK_WATCH_LABEL = "org.nixos.dotfiles-disk-watch"


def _primary_user(payload: str, report: Callable) -> tuple[str, str | None]:
    try:
        primary_user = pwd.getpwuid(os.getuid()).pw_name
    except (KeyError, OSError):
        report("UNKNOWN", "Darwin source", "local account unavailable")
        return payload, None
    report(
        "PASS",
        "Darwin source",
        "required repo files and references found (static check; no Nix evaluation)",
    )
    return payload, primary_user


def check_darwin_source(root: Path, report: Callable) -> tuple[str | None, str | None]:
    """Validate the declared Darwin modules and primary user."""
    host = "nix/hosts/darwin.nix"
    module = "nix/modules/darwin/disk-watch.nix"
    script = "nix/modules/darwin/disk-watch.pl"
    required = (
        "nix/flake.nix",
        "nix/flake.lock",
        host,
        "nix/homebrew-manifest.nix",
        "nix/modules/darwin/homebrew.nix",
        module,
        script,
    )
    try:
        for name in required:
            path = root / name
            if path.resolve(strict=True) != path or not path.is_file():
                report(
                    "FAIL",
                    "Darwin source",
                    f"{name} is not a regular repo source file",
                )
                return None, None
        flake_source = (root / "nix/flake.nix").read_text()
        host_source = (root / host).read_text()
        module_source = (root / module).read_text()
        payload = (root / script).read_bytes().decode()
    except FileNotFoundError:
        report("FAIL", "Darwin source", "required Darwin source missing")
        return None, None
    except (OSError, RuntimeError, ValueError):
        report(
            "UNKNOWN",
            "Darwin source",
            "required Darwin source could not be inspected",
        )
        return None, None

    imports = re.search(r"\bimports\s*=\s*\[([^\]]*)\]", host_source)
    paths = set(re.sub(r"#[^\n]*", "", imports[1]).split()) if imports else set()
    if (
        not re.search(r"(?m)^\s*darwinConfigurations\.local\s*=", flake_source)
        or "./hosts/darwin.nix" not in flake_source
        or not {"../modules/darwin/homebrew.nix", "../modules/darwin/disk-watch.nix"}
        <= paths
        or "builtins.readFile ./disk-watch.pl" not in module_source
        or not payload.strip()
    ):
        report(
            "FAIL",
            "Darwin source",
            "expected flake host, host imports or collector reference missing",
        )
        return None, None
    if (
        "specialArgs = { inherit account; };" not in flake_source
        or "builtins.readFile ./account.json" not in flake_source
        or not re.search(
            r"(?m)^\s*system\.primaryUser\s*=\s*account\.username\s*;",
            host_source,
        )
    ):
        report("FAIL", "Darwin source", "expected local primary user binding missing")
        return payload, None
    return _primary_user(payload, report)


def _read_plist(
    path: Path,
    allowed_root: Path,
    *,
    allow_store_link: bool = False,
) -> dict:
    resolved = path.resolve(strict=True)
    if not resolved.is_relative_to(allowed_root) or not resolved.is_file():
        raise ValueError
    if not allow_store_link and resolved != path:
        raise ValueError
    with resolved.open("rb") as stream:
        data = stream.read(MAX_PLIST_BYTES + 1)
    if len(data) > MAX_PLIST_BYTES:
        raise ValueError
    return plistlib.loads(data)


def check_disk_watch_plists(
    generation: Path,
    payload: str | None,
    installed_path: Path | None,
    report: Callable,
) -> bool | None:
    """Compare generated and installed disk monitor definitions."""
    name = DISK_WATCH_LABEL + ".plist"

    try:
        generated = _read_plist(
            generation / "user/Library/LaunchAgents" / name,
            DARWIN_STORE,
            allow_store_link=True,
        )
    except FileNotFoundError:
        report(
            "WARN",
            "disk-watch generation",
            "active generation does not contain the disk-watch LaunchAgent",
        )
        return None
    except (OSError, RuntimeError, ValueError, ExpatError, OverflowError):
        report(
            "UNKNOWN",
            "disk-watch generation",
            "generated plist could not be inspected",
        )
        return None

    expected = {
        "Label": DISK_WATCH_LABEL,
        "ProcessType": "Background",
        "ProgramArguments": ["/usr/bin/perl", "-e", payload],
        "StartCalendarInterval": {"Weekday": 1, "Hour": 10, "Minute": 0},
    }
    if payload is None:
        report(
            "UNKNOWN",
            "disk-watch generation",
            "generated plist exists; repo collector unavailable for comparison",
        )
    elif generated == expected:
        report(
            "PASS",
            "disk-watch generation",
            "generated plist matches the repo collector and weekly schedule",
        )
    else:
        report(
            "WARN",
            "disk-watch generation",
            "generated plist differs from the repo collector or expected settings",
        )

    if installed_path is None:
        report(
            "UNKNOWN",
            "disk-watch plist",
            "check the installed plist as the configured primary user",
        )
        return None
    try:
        installed = _read_plist(installed_path, installed_path.parent)
    except FileNotFoundError:
        report(
            "FAIL",
            "disk-watch plist",
            "generation includes the agent but installed user plist is missing",
        )
    except (OSError, RuntimeError, ValueError, ExpatError, OverflowError):
        report(
            "UNKNOWN",
            "disk-watch plist",
            "installed user plist could not be inspected",
        )
    else:
        if installed == generated:
            report(
                "PASS",
                "disk-watch plist",
                "installed user plist matches the active generation",
            )
            return True
        report(
            "FAIL",
            "disk-watch plist",
            "installed user plist differs from the active generation",
        )


def _check_registration(
    uid: int,
    installed_path: Path | None,
    *,
    managed: bool | None,
    report: Callable,
) -> None:
    try:
        if installed_path is None:
            report(
                "UNKNOWN",
                "disk-watch launchd",
                "run as the configured primary user with its own HOME",
            )
            return
        result = run_process(
            ["/bin/launchctl", "print", f"gui/{uid}/{DISK_WATCH_LABEL}"],
            check=False,
            capture_output=True,
            env={"LC_ALL": "C"},
            text=True,
            errors="replace",
            timeout=5,
        )
    except (OSError, RuntimeError, KeyError, subprocess.TimeoutExpired):
        report("UNKNOWN", "disk-watch launchd", "GUI registration could not be queried")
        return
    if result.returncode == 0:
        report(
            "PASS",
            "disk-watch launchd",
            "label registered in the current GUI domain (job execution not checked)",
        )
        match = re.search(r"(?m)^\s*path = ([^\r\n]+)$", result.stdout)
        source = Path(match[1]) if match else None
        if source == installed_path and managed:
            report(
                "PASS",
                "disk-watch launchd source",
                "registration points to the user plist that matches the generation",
            )
        elif source == installed_path:
            report(
                "WARN",
                "disk-watch launchd source",
                "registration points to the user plist; "
                "generation management unconfirmed",
            )
        else:
            report(
                "UNKNOWN",
                "disk-watch launchd source",
                "registration source could not be confirmed",
            )
    elif f'Could not find service "{DISK_WATCH_LABEL}"' in result.stderr:
        report(
            "WARN",
            "disk-watch launchd",
            "label not registered in the current GUI domain",
        )
    else:
        report(
            "UNKNOWN",
            "disk-watch launchd",
            "GUI registration unavailable or access denied",
        )


def check_darwin_live(
    home: Path,
    payload: str | None,
    primary_user: str | None,
    report: Callable,
) -> None:
    """Check the active Darwin generation and launch service."""
    if sys.platform != "darwin":
        report("UNKNOWN", "Darwin generation", "live Darwin checks require macOS")
        report(
            "UNKNOWN",
            "disk-watch generation",
            "generated plist check requires macOS",
        )
        report("UNKNOWN", "disk-watch launchd", "GUI registration requires macOS")
        return
    uid = os.getuid()
    installed_path = None
    managed = False
    try:
        account = pwd.getpwuid(uid)
        if (
            uid != 0
            and account.pw_name == primary_user
            and Path(account.pw_dir).resolve() == home.resolve()
        ):
            installed_path = (
                home.resolve() / "Library/LaunchAgents" / (DISK_WATCH_LABEL + ".plist")
            )
    except (OSError, RuntimeError, KeyError):
        pass
    try:
        generation = DARWIN_CURRENT.resolve(strict=True)
        if generation.parent != DARWIN_STORE or not (generation / "activate").is_file():
            report(
                "UNKNOWN",
                "Darwin generation",
                "current-system is not a recognizable Darwin store generation",
            )
            report(
                "UNKNOWN",
                "disk-watch generation",
                "no usable active generation for plist inspection",
            )
        else:
            if DARWIN_PROFILE.resolve() == generation:
                report(
                    "PASS",
                    "Darwin generation",
                    f"current-system matches system profile ({generation.name})",
                )
            else:
                report(
                    "WARN",
                    "Darwin generation",
                    "current-system and system profile select different targets",
                )
            managed = check_disk_watch_plists(
                generation,
                payload,
                installed_path,
                report,
            )
    except (OSError, RuntimeError):
        report(
            "UNKNOWN",
            "Darwin generation",
            "current-system or system profile unavailable",
        )
        report(
            "UNKNOWN",
            "disk-watch generation",
            "no usable active generation for plist inspection",
        )

    _check_registration(uid, installed_path, managed=managed, report=report)
