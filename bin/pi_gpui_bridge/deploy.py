# Copyright (c) 2026 frank30941
"""Preview and install an explicitly selected private plugin with the public adapter."""

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
from pathlib import Path

DIR_MODE = 0o700
FILE_MODE = 0o600
SOURCE = Path(__file__).resolve().with_name("bridge.py")


def check(path: Path, mode: int) -> None:
    """Reject redirected, shared or foreign files and directories."""
    info = path.lstat()
    expected = stat.S_ISDIR if mode == DIR_MODE else stat.S_ISREG
    if (
        path.resolve() != path
        or info.st_uid != os.getuid()
        or not expected(info.st_mode)
        or stat.S_IMODE(info.st_mode) != mode
        or (mode == FILE_MODE and info.st_nlink != 1)
    ):
        msg = "Unsafe ownership, path or permissions"
        raise ValueError(msg)


def read(path: Path) -> bytes:
    """Read a private file only after checking it."""
    check(path, FILE_MODE)
    return path.read_bytes()


def sources(profile: Path) -> tuple[str, dict[str, bytes]]:
    """Only install declared private files. Never scan a plugin directory."""
    files = profile / "files"
    for directory in (profile.parent, profile, files):
        check(directory, DIR_MODE)
    manifest = read(files / "plugin.json")
    plugin = json.loads(manifest)
    name = plugin["id"]
    if (
        not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", name)
        or plugin["protocol"] != 1
        or not Path(plugin["run"][0]).is_absolute()
        or plugin["run"][1:] != ["-I", "-B", "bridge.py"]
        or plugin["permissions"] != ["sessions"]
        or plugin["activation"] != "startup"
    ):
        msg = "Unexpected plugin manifest"
        raise ValueError(msg)
    items = {
        "settings.json": read(files / "settings.json"),
        "tasks.py": read(files / "tasks.py"),
    }
    settings = json.loads(items["settings.json"])
    if (
        not all(
            isinstance(settings.get(field), str) and settings[field]
            for field in ("workspace", "command", "provider", "model")
        )
        or not Path(settings["workspace"]).is_absolute()
        or not isinstance(settings.get("prompts"), list)
        or any(
            not isinstance(item, str) or item in ("status", "new", "model", "test")
            for item in settings["prompts"]
        )
    ):
        msg = "Invalid private settings"
        raise ValueError(msg)
    for extra in json.loads(read(profile / "extras.json")):
        if not re.fullmatch(r"[a-zA-Z0-9_-]+\.(py|md)", extra) or extra in {
            *items,
            "bridge.py",
        }:
            msg = "Invalid or duplicate extra file"
            raise ValueError(msg)
        items[extra] = read(files / extra)
    if SOURCE.is_symlink():
        msg = "Redirected public adapter"
        raise ValueError(msg)
    items["bridge.py"] = SOURCE.read_bytes()
    items["plugin.json"] = manifest
    for filename, content in items.items():
        if filename.endswith(".py"):
            compile(content, filename, "exec")
    return name, items


def digest(data: bytes | None) -> str:
    """Distinguish missing files from empty files."""
    return "-" if data is None else hashlib.sha256(data).hexdigest()


def install(path: Path, data: bytes | None) -> None:
    """Replace a single file atomically or undo a newly created file."""
    if data is None:
        path.unlink()
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        stream.write(data)
    Path(stream.name).replace(path)


def hashes(files: dict[str, bytes | None]) -> dict[str, str]:
    """Hash both sides of an installation to verify restoration."""
    return {key: digest(data) for key, data in files.items()}


def restore(profile: Path, rollback: str, before: dict) -> dict:
    """Refuse damaged snapshots and unrelated installed changes."""
    if not re.fullmatch(r"snapshot-[a-z0-9_]+", rollback):
        msg = "Invalid snapshot identifier"
        raise ValueError(msg)
    backup = profile / rollback
    check(backup, DIR_MODE)
    expected = json.loads(read(backup / "installed.json"))
    if expected["installed"] != hashes(before):
        msg = "Installed files changed since deployment"
        raise ValueError(msg)
    old = {
        key: read(backup / key) if (backup / key).exists() else None for key in before
    }
    if expected["original"] != hashes(old):
        msg = "Damaged snapshot"
        raise ValueError(msg)
    return old


def apply_changes(
    profile: Path,
    target: Path,
    before: dict,
    after: dict,
    changes: list[str],
) -> None:
    """Back up files outside the checkout and leave the socket alone."""
    snapshot = Path(tempfile.mkdtemp(prefix="snapshot-", dir=profile))
    for key, data in before.items():
        if data is not None:
            install(snapshot / key, data)
    install(
        snapshot / "installed.json",
        json.dumps({"installed": hashes(after), "original": hashes(before)}).encode(),
    )
    sys.stdout.write(f"Snapshot: {snapshot.name}\n")
    target.mkdir(mode=DIR_MODE, parents=True, exist_ok=True)
    check(target, DIR_MODE)
    applied = []
    try:
        for key in changes:
            install(target / key, after[key])
            applied.append(key)
    except OSError:
        for key in reversed(applied):
            install(target / key, before[key])
        raise


def deploy(home: Path, token: str | None = None, rollback: str | None = None) -> str:
    """Bind approval to the previewed bytes, target and operation."""
    profile = home / ".config/dotfiles-local-tools/pi-gpui-bridge"
    name, items = sources(profile)
    target = home / "Library/Application Support/pi-gpui/plugins" / name
    if target.resolve() != target or target.is_symlink():
        msg = "Redirected plugin destination"
        raise ValueError(msg)
    if target.exists():
        check(target, DIR_MODE)
    before = {
        key: read(target / key)
        if (target / key).exists() or (target / key).is_symlink()
        else None
        for key in items
    }
    after = restore(profile, rollback, before) if rollback else items
    changes = [key for key, data in after.items() if before[key] != data]
    for key in changes:
        op = (
            "remove"
            if after[key] is None
            else "create"
            if before[key] is None
            else "replace"
        )
        sys.stdout.write(f"{op} {key}\n")
    if not changes:
        sys.stdout.write("Up to date\n")
        return ""
    plan = [
        str(target),
        rollback,
        [(key, digest(before[key]), digest(after[key])) for key in items],
    ]
    fingerprint = hashlib.sha256(json.dumps(plan).encode()).hexdigest()
    if token is None:
        sys.stdout.write(f"Preview only. Apply with --apply {fingerprint}\n")
        return fingerprint
    if token != fingerprint:
        msg = "Plan changed. Preview again."
        raise ValueError(msg)
    apply_changes(profile, target, before, after, changes)
    return fingerprint


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", metavar="PREVIEW_HASH")
    parser.add_argument("--rollback", metavar="SNAPSHOT")
    args = parser.parse_args()
    os.umask(0o077)
    deploy(Path.home(), args.apply, args.rollback)
