# Copyright (c) 2026 frank30941
"""Validate pinned versions in mise declarations."""

import re
import tomllib


def parse_tools(content: str) -> dict:
    """Read mise declarations from either a file or a staged blob."""
    tools = tomllib.loads(content).get("tools", {})
    if not isinstance(tools, dict):
        msg = "[tools] must be a table"
        raise TypeError(msg)
    return tools


def check_version(value: object) -> None:
    """Reject floating or incomplete tool versions."""
    if isinstance(value, str) and value.strip():
        if any(part.strip().casefold() == "latest" for part in value.split(":")):
            msg = "latest is forbidden; use a reviewed explicit version"
            raise ValueError(msg)
        if not re.fullmatch(
            r"v?\d+(?:\.\d+){2,}(?:[a-zA-Z][\w.-]*|[-+][\w.+-]+)?|ref:[0-9a-fA-F]{40}|ref:[0-9a-fA-F]{64}",
            value,
        ):
            msg = (
                "use a full release version or ref:<full "
                "commit>; floating requests are forbidden"
            )
            raise ValueError(msg)
    elif isinstance(value, dict) and "version" in value:
        check_version(value["version"])
    elif isinstance(value, list) and value:
        for entry in value:
            check_version(entry)
    else:
        msg = "an explicit version is required; implicit latest is forbidden"
        raise ValueError(msg)
