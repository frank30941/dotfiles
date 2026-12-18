# Copyright (c) 2026 frank30941
"""Offline evaluation using synthetic outcomes only."""

import json
import runpy
import sys
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

import pytest
from hamcrest import assert_that, equal_to, is_in, none, not_

ROOT = Path(__file__).resolve().parents[1]
summarize = runpy.run_path(str(ROOT / "experiments/pii-semantic/metrics.py"))[
    "summarize"
]


def outcome(
    expected: str = "ALLOW",
    actual: str = "ALLOW",
    ms: float = 0.0,
    lang: str = "zh",
    rule: str = "PII-008",
) -> dict:
    """Construct a synthetic classification result."""
    return {
        "expected": expected,
        "actual": actual,
        "ms": ms,
        "lang": lang,
        "rule": rule,
    }


def test_counts_and_grouping() -> None:
    """Verify counts and grouping."""
    rows = [
        outcome("REVIEW", "REVIEW", 0.5),
        outcome("REVIEW", "ALLOW", 1.2),
        outcome("ALLOW", "REVIEW", 2.0, "en"),
        outcome("ALLOW", "REVIEW", 2.1, "en"),
        outcome("ALLOW", "ALLOW", 4.0, "zh", "PII-010"),
        outcome("REVIEW", "ERROR", 30.0, "en", "PII-010"),
    ]
    result = summarize(rows)
    assert_that(
        result["overall"],
        equal_to(
            {
                "total": 6,
                "tp": 1,
                "tn": 1,
                "fp": 2,
                "fn": 1,
                "errors": 1,
                "coverage": 5 / 6,
                "precision": 1 / 3,
                "recall": 0.5,
                "p50_ms": 2.0,
                "p95_ms": 30.0,
            },
        ),
    )
    groups = result["groups"]
    assert_that(groups["zh/PII-008"]["fn"], equal_to(1))
    assert_that(groups["en/PII-008"]["fp"], equal_to(2))
    assert_that(groups["zh/PII-010"]["tn"], equal_to(1))
    assert_that(groups["en/PII-010"]["errors"], equal_to(1))
    assert_that(result, equal_to(json.loads(json.dumps(result, allow_nan=False))))


def test_nearest_rank() -> None:
    """Verify nearest rank."""
    result = summarize([outcome(ms=n) for n in range(20, 0, -1)])["overall"]
    assert_that(result["p50_ms"], equal_to(10))
    assert_that(result["p95_ms"], equal_to(19))
    assert_that(result["coverage"], equal_to(1.0))
    assert_that(result["precision"], none())
    assert_that(result["recall"], none())


def test_empty_grid_and_failed_attempts() -> None:
    """Verify empty grid and failed attempts."""
    empty = summarize([])
    assert_that(len(empty["groups"]), equal_to(4))
    for group in empty["groups"].values():
        assert_that(group, equal_to(empty["overall"]))
        for key in ("coverage", "precision", "recall", "p50_ms", "p95_ms"):
            assert_that(group[key], none())
    result = summarize([outcome(actual="ERROR"), outcome("REVIEW", "ERROR")])["overall"]
    assert_that(result["errors"], equal_to(2))
    assert_that(result["coverage"], equal_to(0.0))
    assert_that(result["p50_ms"], equal_to(0.0))
    assert_that(result["precision"], none())
    assert_that(result["recall"], none())
    assert_that(
        bool(any(result[key] for key in ("tp", "tn", "fp", "fn"))),
        equal_to(obj=False),
    )


def test_invalid_or_extra_data_not_disclosed() -> None:
    """Verify invalid or extra data not disclosed."""
    marker = "synthetic-sensitive-input"
    stream = StringIO()
    with redirect_stdout(stream), redirect_stderr(stream):
        assert_that(
            marker,
            not_(is_in(json.dumps(summarize([dict(outcome(), text=marker)])))),
        )
        invalid = [{key: marker} for key in outcome()]
        invalid.extend(
            {"ms": value} for value in (-1, True, None, float("nan"), float("inf"))
        )
        invalid.append({"expected": "ERROR"})
        for item in invalid:
            with pytest.raises(ValueError, match="Invalid evaluation row") as exc:
                summarize([outcome() | item])
            assert_that(marker, not_(is_in(str(exc.value))))
        for container in (None, {}, (), marker):
            with pytest.raises(ValueError, match=r"^Invalid evaluation rows$"):
                summarize(container)
        for rows in ([None], [{}], [marker]):
            with pytest.raises(ValueError, match=r"^Invalid evaluation row$"):
                summarize(rows)
    assert_that(stream.getvalue(), equal_to(""))


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, *sys.argv[1:]]))
