# Copyright (c) 2026 frank30941
"""Aggregate synthetic classification results without exposing individual inputs."""

from collections import Counter
from sys import float_info

LANGUAGES = ("zh", "en")
RULES = ("PII-008", "PII-010")
LABELS = ("REVIEW", "ALLOW")


def classification(rows: list[dict]) -> dict:
    # REVIEW is positive. ERROR reduces coverage and has no predicted class.
    """Count outcomes for the supplied decision pairs."""
    pairs = Counter((row["expected"], row["actual"]) for row in rows)
    tp = pairs["REVIEW", "REVIEW"]
    tn = pairs["ALLOW", "ALLOW"]
    fp = pairs["ALLOW", "REVIEW"]
    fn = pairs["REVIEW", "ALLOW"]
    classified = tp + tn + fp + fn
    total = len(rows)
    return {
        "total": total,
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "errors": total - classified,
        "coverage": classified / total if total else None,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
    }


def _metrics(rows: list[dict]) -> dict:
    total = len(rows)
    latencies = sorted(row["ms"] for row in rows)

    def percentile(p: float) -> float:
        # Nearest rank over all attempts, including errors and timeouts.
        return latencies[(p * total - 1) // 100] if total else None

    return {
        **classification(rows),
        "p50_ms": percentile(50),
        "p95_ms": percentile(95),
    }


class _RowTypeError(TypeError):
    """An evaluation container or entry has the wrong shape."""


def _group_rows(rows: list[dict]) -> dict[str, list[dict]]:
    """Validate records and build every language/rule bucket in one pass."""
    if not isinstance(rows, list):
        msg = "Invalid evaluation rows"
        raise _RowTypeError(msg)
    groups = {f"{lang}/{rule}": [] for lang in LANGUAGES for rule in RULES}
    for row in rows:
        if not isinstance(row, dict):
            msg = "Invalid evaluation row"
            raise _RowTypeError(msg)
        if (
            row.get("lang") not in LANGUAGES
            or row.get("rule") not in RULES
            or row.get("expected") not in LABELS
            or row.get("actual") not in (*LABELS, "ERROR")
            or type(row.get("ms")) not in (int, float)
            or not 0 <= row["ms"] <= float_info.max
        ):
            msg = "Invalid evaluation row"
            raise ValueError(msg)
        groups[f"{row['lang']}/{row['rule']}"].append(row)
    return groups


def summarize(rows: list[dict]) -> dict:
    """Report malformed input as ValueError without disclosing individual records."""
    try:
        groups = _group_rows(rows)
    except _RowTypeError as exc:
        raise ValueError(str(exc)) from None
    return {
        "overall": _metrics(rows),
        "groups": {key: _metrics(group) for key, group in groups.items()},
    }
