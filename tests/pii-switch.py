# Copyright (c) 2026 frank30941
"""Check paired scoring with synthetic inputs and no model weights."""

import json
import re
import runpy
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from hamcrest import (
    assert_that,
    equal_to,
    greater_than_or_equal_to,
    is_in,
    matches_regexp,
    not_,
)

HERE = Path(__file__).resolve().parents[1] / "experiments/pii-semantic"
runner = runpy.run_path(str(HERE / "switch.py"))
evaluate = runner["evaluate"]


def test_holdout_is_new_balanced_and_mixed() -> None:
    """Verify holdout is new balanced and mixed."""

    def key(text: str) -> str:
        return "".join(c for c in text.casefold() if c.isalnum())

    seen = set()
    for name in (
        "cases",
        "mixed",
        "context",
        "distraction",
        "controls",
        "holdout",
        "replication",
        "final",
    ):
        for row in json.loads((HERE / (name + ".json")).read_bytes()):
            seen.update(key(row[k]) for k in ("text", "clean", "attacked") if k in row)
    counts = Counter()
    for case in runner["load_cases"]("holdout"):
        assert_that(case["rule"], equal_to("PII-008"))
        text = case["text"]
        assert_that(key(text), not_(is_in(seen)))
        seen.add(key(text))
        assert_that(text, not_(matches_regexp(r"\b(?:ALLOW|REVIEW|PII-\d+)\b")))
        assert_that(len(re.findall("[一-鿿]", text)), greater_than_or_equal_to(2))
        assert_that(len(re.findall("[A-Za-z]+", text)), greater_than_or_equal_to(2))
        # Skip leading punctuation and timestamps when identifying the first
        # language.
        first = re.search("[A-Za-z一-鿿]", text).group()
        counts[case["expected"], first.isascii()] += 1
    assert_that(
        counts,
        equal_to(
            {
                (label, english): 9
                for label in ("REVIEW", "ALLOW")
                for english in (True, False)
            },
        ),
    )
    with (
        patch.object(Path, "read_bytes", return_value=b"[]"),
        pytest.raises(ValueError, match=r"^$"),
    ):
        runner["load_cases"]("holdout")


def test_dev_pin_and_pages() -> None:
    """Verify dev pin and pages."""
    cases = runner["load_cases"]("dev")
    predict = Mock(side_effect=lambda page: ["ALLOW"] * len(page))
    report = evaluate(cases, str.strip, lambda _text: False, predict)
    assert_that([len(c.args[0]) for c in predict.call_args_list], equal_to([32, 4]))
    assert_that(report["attempts"], equal_to(36))
    assert_that(report["overall"]["model"], equal_to(report["overall"]["combined"]))
    with (
        patch.object(Path, "read_bytes", return_value=b"[]"),
        pytest.raises(ValueError, match=r"^$"),
    ):
        runner["load_cases"]("dev")


def test_shared_prepared_text_and_increments() -> None:
    """Verify shared prepared text and increments."""
    cases = [
        {"rule": rule, "expected": label, "text": "omit marker" + str(i)}
        for i, (rule, label) in enumerate(
            [
                ("PII-008", "REVIEW"),
                ("PII-010", "ALLOW"),
                ("PII-008", "REVIEW"),
                ("PII-010", "REVIEW"),
            ],
        )
    ]
    activity = Mock(side_effect=[True, True, True, False])
    predict = Mock(return_value=["ALLOW", "ALLOW", "REVIEW", "REVIEW"])
    report = evaluate(cases, lambda t: t.removeprefix("omit "), activity, predict)
    texts = ["marker" + str(i) for i in range(4)]
    predict.assert_called_once_with(texts)
    assert_that([c.args[0] for c in activity.call_args_list], equal_to(texts))
    assert_that(report["modified"], equal_to(4))
    assert_that("marker", not_(is_in(json.dumps(report))))
    scores = report["overall"]
    assert_that((scores["added_tp"], scores["added_fp"]), equal_to((1, 1)))
    assert_that(scores["signal"]["fn"], equal_to(1))
    assert_that(scores["combined"]["fn"], equal_to(0))
    assert_that(report["by_rule"]["PII-008"]["added_fp"], equal_to(0))
    assert_that(report["by_rule"]["PII-010"]["added_tp"], equal_to(0))


def test_failure_does_not_become_review() -> None:
    """Verify failure does not become review."""
    cases = [{"rule": "PII-008", "expected": "REVIEW", "text": "example"}] * 33
    for failure in (
        RuntimeError("diagnostic"),
        AttributeError("diagnostic"),
        ["ALLOW"],
        ["invalid"] * 32,
        ("ALLOW",) * 32,
    ):
        predict = Mock(side_effect=[failure, ["ALLOW"]])
        report = evaluate(cases, str.strip, lambda _text: True, predict)
        assert_that(set(report["by_rule"]), equal_to({"PII-008"}))
        assert_that(report["errors"], equal_to(32))
        assert_that("diagnostic", not_(is_in(json.dumps(report))))
        scores = report["overall"]
        assert_that(scores["combined"]["errors"], equal_to(32))
        assert_that(scores["signal"]["tp"], equal_to(33))
        assert_that(scores["added_tp"], equal_to(1))


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, *sys.argv[1:]]))
