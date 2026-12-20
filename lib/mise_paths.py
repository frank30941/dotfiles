# Copyright (c) 2026 frank30941
"""Resolve mise data without consulting the current working directory."""

from collections.abc import Mapping
from pathlib import Path


def mise_data_dir(home: Path, env: Mapping[str, str]) -> Path:
    """Ignore empty or relative overrides at each level."""
    data = Path(env.get("MISE_DATA_DIR", ""))
    if data.is_absolute():
        return data
    base = Path(env.get("XDG_DATA_HOME", ""))
    if not base.is_absolute():
        base = home / ".local/share"
    return base / "mise"
