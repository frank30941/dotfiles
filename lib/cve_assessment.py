# Copyright (c) 2026 frank30941
"""Separate advisory signals, build applicability and runtime evidence."""


def assessment(
    source_status: str,
    *,
    version: str = "unknown",
    platform: str = "unknown",
    component: str = "unknown",
    patch: str = "unknown",
) -> dict:
    """Require independent build evidence before assigning a local verdict."""
    status, reason = "unknown", "missing_build_evidence"
    if patch == "complete":
        status, reason = "fixed", "verified_patch"
    elif platform == "excluded" or component == "absent":
        status, reason = "not_affected", "verified_exclusion"
    elif (
        version == "affected"
        and platform == "applicable"
        and component == "present"
        and patch == "absent"
    ):
        status, reason = "affected", "verified_unpatched_build"
    return {
        "status": status,
        "reason": reason,
        "source_status": source_status,
        "version": version,
        "platform": platform,
        "component": component,
        "patch": patch,
        "actual_use": "unknown",
        "exposure": "unknown",
    }
