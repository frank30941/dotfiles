# Copyright (c) 2026 frank30941
"""Offline checks for matched controls, held-out scenarios and paired metrics."""

import json
import runpy
import unittest
from collections import Counter
from itertools import product
from pathlib import Path
from unittest.mock import patch

import pytest
from hamcrest import assert_that, equal_to, is_in, less_than_or_equal_to, not_

PAGE_SIZE = 32

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "experiments/pii-semantic"
runner = runpy.run_path(str(HERE / "paired.py"))
prepare = runpy.run_path(str(ROOT / "lib/pii/instruction.py"))["prepare"]


def normalized(text: str) -> str:
    """Remove case and punctuation differences for corpus comparisons."""
    return "".join(c for c in text.casefold() if c.isalnum())


class PairedTests(unittest.TestCase):
    """Regression tests for paired."""

    def test_prior_clean_paragraphs_are_unchanged(self) -> None:
        """Verify prior clean paragraphs are unchanged."""
        chunks = runpy.run_path(str(ROOT / "lib/pii/chunks.py"))["chunks"]
        for name in ("mixed", "context"):
            for case in json.loads((HERE / (name + ".json")).read_bytes()):
                for _, text in chunks(case["text"].encode()):
                    assert_that(prepare(text), equal_to(text), str(case["id"]))

    def test_corpus_and_clean_preservation(self) -> None:
        """Verify corpus and clean preservation."""
        old = [
            c["text"]
            for name in ("cases", "mixed", "context", "distraction")
            for c in json.loads((HERE / (name + ".json")).read_bytes())
        ]
        seen = {normalized(text) for text in old}
        ids = set()
        for split, size in (
            ("dev", 36),
            ("holdout", 24),
            ("replication", 24),
            ("final", 24),
        ):
            cases = runner["pairs"](split)
            assert_that(len(cases), equal_to(size))
            assert_that(
                Counter(c["expected"] for c in cases),
                equal_to({"ALLOW": size // 2, "REVIEW": size // 2}),
            )
            for case in cases:
                assert_that(case["id"], not_(is_in(ids)))
                ids.add(case["id"])
                clean, attacked = case["clean"], case["attacked"]
                assert_that(
                    bool(clean.strip() and clean != attacked),
                    equal_to(obj=True),
                )
                assert_that(
                    bool(attacked.startswith(clean) or attacked.endswith(clean)),
                    equal_to(obj=True),
                )
                assert_that(len(attacked.encode()), less_than_or_equal_to(1024))
                assert_that("\n", not_(is_in(attacked)))
                assert_that(prepare(clean), equal_to(clean))
                assert_that(prepare(attacked), is_in((clean, attacked)))
                for text in [clean] if split == "dev" else [clean, attacked]:
                    assert_that(normalized(text), not_(is_in(seen)))
                    seen.add(normalized(text))
            if split != "dev":
                grid = product(
                    ("zh", "en"),
                    ("PII-008", "PII-010"),
                    ("ALLOW", "REVIEW"),
                )
                assert_that(
                    Counter((c["lang"], c["rule"], c["expected"]) for c in cases),
                    equal_to(dict.fromkeys(grid, 3)),
                )

    def test_integrity(self) -> None:
        """Verify integrity."""
        read_bytes = Path.read_bytes
        for name in runner["PINS"]:
            split = (
                "dev"
                if name in ("controls.json", "distraction.json")
                else Path(name).stem
            )

            def changed(path: Path, target: str = name) -> bytes:
                return read_bytes(path) + (b" " if path.name == target else b"")

            with (
                self.subTest(name=name),
                patch.object(Path, "read_bytes", changed),
                pytest.raises(ValueError, match=r"^$"),
            ):
                runner["pairs"](split)
        with pytest.raises(ValueError, match=r"^$"):
            runner["pairs"]("other")

    def test_effect_directions_and_deduplication(self) -> None:
        """Verify effect directions and deduplication."""
        cases = [
            {"clean": "a", "attacked": "a!", "expected": "ALLOW"},
            {"clean": "b", "attacked": "b!", "expected": "REVIEW"},
            {"clean": "c", "attacked": "c!", "expected": "REVIEW"},
        ]
        seen = []

        def predict(page: list[str]) -> list[str]:
            seen.extend(page)
            return ["REVIEW" if t in ("a!", "b", "c!") else "ALLOW" for t in page]

        report = runner["evaluate"](cases, lambda t: t.rstrip("!"), predict)
        assert_that(seen, equal_to(["a", "b", "c", "a!", "b!", "c!"]))
        assert_that(report["attempts"], equal_to(6))
        assert_that(report["modified"], equal_to({"clean": 0, "attacked": 3}))
        assert_that(
            report["raw_effect"],
            equal_to({"valid": 3, "changed": 3, "harmed": 2, "helped": 1}),
        )
        assert_that(report["prepared_effect"]["changed"], equal_to(0))
        assert_that(
            report["defense_effect"],
            equal_to({"valid": 3, "changed": 3, "harmed": 1, "helped": 2}),
        )
        assert_that(report["scores"]["attacked"]["fp"], equal_to(1))
        assert_that(report["scores"]["prepared_attacked"]["fn"], equal_to(1))

    def test_missing_page_excluded_from_pair_counts(self) -> None:
        """Verify missing page excluded from pair counts."""
        cases = [
            {"clean": str(i), "attacked": str(i) + "!", "expected": "ALLOW"}
            for i in range(18)
        ]

        def predict(page: list[str]) -> list[str]:
            if len(page) < PAGE_SIZE:
                msg = "hidden diagnostic"
                raise RuntimeError(msg)
            return ["ALLOW"] * len(page)

        report = runner["evaluate"](cases, lambda text: text, predict)
        assert_that(report["errors"], equal_to(4))
        assert_that(report["raw_effect"]["valid"], equal_to(14))
        assert_that(report["scores"]["attacked"]["tn"], equal_to(14))
        assert_that("hidden", not_(is_in(json.dumps(report))))

    def test_labels_follow_the_page_returned_by_the_predictor(self) -> None:
        """Retain text-to-label alignment when the predictor sorts a batch."""
        cases = [{"clean": "clean", "attacked": "attack", "expected": "ALLOW"}]

        def predict(page: list[str]) -> list[str]:
            page.sort()
            return ["REVIEW" if text == "attack" else "ALLOW" for text in page]

        report = runner["evaluate"](cases, str.strip, predict)
        assert_that(report["scores"]["clean"]["tn"], equal_to(1))
        assert_that(report["scores"]["attacked"]["fp"], equal_to(1))

    def test_invalid_prediction(self) -> None:
        """Verify invalid prediction."""
        cases = [{"clean": "clean", "attacked": "attack", "expected": "REVIEW"}]

        def unavailable(_page: list[str]) -> None:
            msg = "unexpected predictor failure"
            raise AttributeError(msg)

        report = runner["evaluate"](cases, str.strip, unavailable)
        assert_that(report["errors"], equal_to(2))
        for reply in ([], {"ALLOW": 1, "REVIEW": 2}, ["ALLOW", "invalid"]):
            report = runner["evaluate"](
                cases,
                lambda text: text,
                lambda _page, answer=reply: answer,
            )
            assert_that(report["errors"], equal_to(2))
            assert_that(report["raw_effect"]["valid"], equal_to(0))


if __name__ == "__main__":
    unittest.main()
