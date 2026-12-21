# Copyright (c) 2026 frank30941
"""Public Git identity and path rules without profile or repository access."""

import re
from itertools import pairwise

_PRIVATE = {
    "git-personal.conf",
    "git-work.conf",
    "git-public.conf",
    "ssh-git.conf",
    "gitnexus.json",
    "gitnexus-runtime.json",
    "openviking.json",
    "android-avd",
    "obsidian-vault.path",
    "cortex-mcp-server.path",
    "secrets.zsh",
    "monorepo-test-env.zsh",
}
_ENTRIES = {
    "config/git/personal.conf",
    "config/git/public.conf",
    "config/git/work.conf",
    "config/git/ssh-github.conf",
}
_NOREPLY = re.compile(
    rb"(?:[1-9][0-9]*\+)?[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?@users\.noreply\.github\.com",
)


def is_noreply(email: bytes) -> bool:
    """Require the complete GitHub noreply address."""
    return _NOREPLY.fullmatch(email) is not None


def private_path(path: str) -> bool:
    """Identify paths reserved for credentials or machine-local state."""
    parts = path.casefold().split("/")
    if "private-backup" in parts or any(
        parent == ".config" and child in ("dotfiles", "dotfiles-local-tools")
        for parent, child in pairwise(parts)
    ):
        return True
    if parts[0] == "git":
        return True
    if (
        parts[:2] == ["config", "git"]
        and parts[-1].endswith(".conf")
        and path not in _ENTRIES
    ):
        return True
    return any(
        name in _PRIVATE
        or name.endswith((".pem", ".key", ".p12", ".pfx", ".env"))
        or (name.startswith(".env.") and name != ".env.example")
        for name in parts
    )
