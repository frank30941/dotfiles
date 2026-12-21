# Copyright (c) 2026 frank30941
"""Fixed toolchain for isolated updates, independent of project mise settings."""

from collections.abc import Mapping
from pathlib import Path

# Explicit command-policy pins. Review alongside the global mise declarations.
NODE_VERSION = "24.24.0"
GITNEXUS_VERSION = "1.6.12"
_INSTALLS = Path(".local/share/mise/installs")


def executable(home: Path) -> Path:
    """Return the only GitNexus entry accepted by the updater command policy."""
    return (
        home
        / _INSTALLS
        / "npm-gitnexus"
        / GITNEXUS_VERSION
        / "node_modules/.bin/gitnexus"
    )


def environment(home: Path, index: Path, environ: Mapping[str, str]) -> dict[str, str]:
    """Keep only the approved host variables and use the pinned Node first."""
    node = home / _INSTALLS / "node" / NODE_VERSION / "bin"
    env = {
        k: environ[k]
        for k in ("HOME", "USER", "LOGNAME", "TMPDIR", "SSH_AUTH_SOCK")
        if k in environ
    }
    env.update(
        PATH=f"{node}:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin",
        GIT_TERMINAL_PROMPT="0",
        GIT_LFS_SKIP_SMUDGE="1",
        GIT_OPTIONAL_LOCKS="0",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_SSH_COMMAND=(
            "/usr/bin/ssh -oBatchMode=yes -oStrictHostKeyChecking=yes -oForwardAgent=no"
        ),
        GITNEXUS_STORAGE_PATH=str(index),
        GITNEXUS_LBUG_EXTENSION_INSTALL="load-only",
    )
    return env


def fts_schema(nexus: Path) -> Path:
    """Locate exactly one installed GitNexus full-text search schema."""
    matches = list(
        (nexus.parent.parent / ".mise").glob(
            "gitnexus@*/node_modules/gitnexus/dist/core/search/fts-schema.js",
        ),
    )
    if len(matches) != 1 or not matches[0].is_file():
        msg = "ambiguous FTS schema"
        raise ValueError(msg)
    return matches[0]
