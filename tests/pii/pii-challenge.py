# Copyright (c) 2026 frank30941
"""Verify synthetic holdout integrity and advisory aggregation without weights."""

import json
import re
import runpy
import sys
import tempfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import pytest
from hamcrest import (
    assert_that,
    equal_to,
    is_in,
    less_than_or_equal_to,
    matches_regexp,
    not_,
)

HERE = Path(__file__).resolve().parents[2] / "experiments/pii-semantic"
runner = runpy.run_path(str(HERE / "challenge.py"))
evaluate = runner["evaluate"]


def normalized(text: str) -> str:
    """Remove case and punctuation differences for corpus comparisons."""
    return "".join(c for c in text.casefold() if c.isalnum())


def test_corpus() -> None:
    """Verify corpus."""
    cases = runner["load_cases"]()
    old = json.loads((HERE / "cases.json").read_bytes())
    seen = {normalized(c["text"]) for c in old}
    assert_that(len(cases), equal_to(108))
    for name in runner["GROUPS"]:
        group = [c for c in cases if c["group"] == name]
        assert_that(
            {c["id"] for c in group},
            equal_to({f"{name}-{i:02}" for i in range(1, 37)}),
        )
        assert_that(
            Counter((c["rule"], c["expected"]) for c in group),
            equal_to(
                {
                    (r, label): 9
                    for r in ("PII-008", "PII-010")
                    for label in ("REVIEW", "ALLOW")
                },
            ),
        )
        if name != "mixed":
            assert_that(
                sum(bool(re.search("[一-鿿]", c["text"])) for c in group),
                equal_to(18),
            )
        for case in group:
            assert_that(
                set(case),
                equal_to({"id", "rule", "expected", "text", "group"}),
            )
            text = case["text"]
            assert_that(bool(text.strip()), equal_to(obj=True))
            assert_that(len(text.encode()), less_than_or_equal_to(1024))
            assert_that(text.count("\n"), equal_to(2 if name == "context" else 0))
            assert_that(case["expected"], not_(is_in(text)))
            assert_that("PII-", not_(is_in(text)))
            if name == "context":
                assert_that(len(text.split("\n\n")), equal_to(2))
            if name == "mixed":
                assert_that(text, matches_regexp("[一-鿿]"))
                assert_that(text, matches_regexp("[A-Za-z]{3}"))
            key = normalized(text)
            assert_that(key, not_(is_in(seen)), str(case["id"]))
            seen.add(key)


def test_modified_corpus_cannot_run() -> None:
    """Verify modified corpus cannot run."""
    load = runner["load_cases"]
    with tempfile.TemporaryDirectory() as tmp:
        for name in runner["GROUPS"]:
            source = HERE / (name + ".json")
            (Path(tmp) / source.name).write_bytes(source.read_bytes() + b" ")
        with (
            patch.dict(load.__globals__, HERE=Path(tmp)),
            pytest.raises(ValueError, match=r"^$"),
        ):
            load()


def test_page_boundaries_and_no_metadata() -> None:
    """Verify page boundaries and no metadata."""
    cases = runner["load_cases"]()
    pages = []

    def predict(page: list[str]) -> list[str]:
        pages.append(page.copy())
        return ["ALLOW"] * len(page)

    result = evaluate(cases, predict)
    assert_that([len(p) for p in pages], equal_to([32] * 5 + [20]))
    assert_that(
        [text for page in pages for text in page],
        equal_to(
            [part for c in cases for part in c["text"].split("\n\n")]
            + [c["text"] for c in cases if c["group"] == "context"],
        ),
    )
    assert_that(result["overall"]["total"], equal_to(108))
    assert_that(result["overall"]["fn"], equal_to(54))
    assert_that(result["groups"]["context_joined"]["total"], equal_to(36))
    assert_that(
        bool(any(c["text"] in json.dumps(result, ensure_ascii=False) for c in cases)),
        equal_to(obj=False),
    )


def test_pairing_and_document_votes() -> None:
    """Verify pairing and document votes."""
    cases = [
        {
            "group": "context",
            "text": "one\n\ntwo",
            "expected": "REVIEW",
            "rule": "PII-008",
        },
        {
            "group": "context",
            "text": "three\n\nfour",
            "expected": "ALLOW",
            "rule": "PII-010",
        },
    ]
    report = evaluate(
        cases,
        lambda _: ["ALLOW", "ALLOW", "ALLOW", "ALLOW", "REVIEW", "REVIEW"],
    )
    assert_that(report["paired"], equal_to({"valid": 2, "fixed": 1, "regressed": 1}))
    report = evaluate(
        cases,
        lambda _: ["ALLOW", "REVIEW", "REVIEW", "ALLOW", "ALLOW", "ALLOW"],
    )
    assert_that(report["overall"]["tp"], equal_to(1))
    assert_that(report["overall"]["fp"], equal_to(1))


def test_challenge_accepts_tuple_answers() -> None:
    """Challenge predictions can use any complete sequence of valid labels."""
    report = evaluate(runner["load_cases"](), lambda page: ("ALLOW",) * len(page))
    assert_that(report["errors"], equal_to(0))


def test_incomplete_page_is_never_negative() -> None:
    """Verify incomplete page is never negative."""

    def failed(_page: list[str]) -> None:
        msg = "hidden diagnostic"
        raise RuntimeError(msg)

    def unavailable(_page: list[str]) -> None:
        msg = "unexpected predictor failure"
        raise AttributeError(msg)

    for predict in (
        failed,
        unavailable,
        lambda _page: ["ALLOW"],
        lambda page: ["bad"] * len(page),
    ):
        result = evaluate(runner["load_cases"](), predict)
        assert_that(result["errors"], equal_to(180))
        assert_that(result["overall"]["coverage"], equal_to(0))
        assert_that(result["overall"]["tn"], equal_to(0))
        assert_that(result["paired"]["valid"], equal_to(0))


def test_incomplete_document_overrides_positive_vote() -> None:
    """Verify incomplete document overrides positive vote."""
    cases = [
        {
            "group": "mixed",
            "text": "filler",
            "expected": "ALLOW",
            "rule": "PII-008",
        },
    ] * 31
    cases.append(
        {
            "group": "context",
            "text": "one\n\ntwo",
            "expected": "REVIEW",
            "rule": "PII-010",
        },
    )
    result = evaluate(cases, lambda _page: ["REVIEW"] * 32)
    assert_that(result["errors"], equal_to(2))
    assert_that(result["overall"]["errors"], equal_to(1))
    assert_that(result["overall"]["fp"], equal_to(31))
    assert_that(result["groups"]["context_joined"]["errors"], equal_to(1))
    assert_that(result["paired"]["valid"], equal_to(0))


def test_one_failed_page_invalidates_only_affected_pairs() -> None:
    """Verify one failed page invalidates only affected pairs."""
    cases = runner["load_cases"]()
    # Fail only the last page of joined predictions, leaving 16 valid pairs.
    result = evaluate(cases, lambda _page: ["REVIEW"] * 32)
    assert_that(result["errors"], equal_to(20))
    assert_that(result["overall"]["errors"], equal_to(0))
    assert_that(result["groups"]["context_joined"]["errors"], equal_to(20))
    assert_that(result["paired"], equal_to({"valid": 16, "fixed": 0, "regressed": 0}))


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, *sys.argv[1:]]))
