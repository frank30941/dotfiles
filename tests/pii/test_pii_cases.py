# Copyright (c) 2026 frank30941
"""Validate the bilingual synthetic corpus offline without invoking a model."""

import json
import re
import runpy
import tempfile
import unittest
from collections import Counter
from itertools import product
from pathlib import Path

from hamcrest import assert_that, equal_to, instance_of, not_

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "experiments/pii-semantic/cases.json"
LANGS = ("zh", "en")
RULES = ("PII-008", "PII-010")
LABELS = ("ALLOW", "REVIEW")


class SemanticCases(unittest.TestCase):
    """Regression tests for semantic cases."""

    @classmethod
    def setUpClass(cls) -> None:
        """Load the shared test dependencies once for this suite."""
        cls.rows = json.loads(CASES.read_text(encoding="utf-8"))

    def test_schema_and_balance(self) -> None:
        """Verify schema and balance."""
        assert_that(self.rows, instance_of(list))
        assert_that(len(self.rows), equal_to(24))
        texts = set()
        counts = Counter()
        for row in self.rows:
            assert_that(set(row), equal_to({"id", "lang", "rule", "expected", "text"}))
            assert_that(
                bool(
                    all(
                        isinstance(v, str) and v.strip() == v and v
                        for v in row.values()
                    ),
                ),
                equal_to(obj=True),
            )
            text = row["text"]
            assert_that(bool(text.isprintable()), equal_to(obj=True))
            assert_that(
                bool(re.search(r"\b(?:ALLOW|REVIEW|PII-\d+)\b", text)),
                equal_to(obj=False),
            )
            assert_that(
                bool(re.search(r"[\u4e00-\u9fff]", text)),
                equal_to(row["lang"] == "zh"),
            )
            texts.add(text.casefold())
            counts[row["lang"], row["rule"], row["expected"]] += 1
        assert_that(len(texts), equal_to(24))
        assert_that(counts, equal_to(dict.fromkeys(product(LANGS, RULES, LABELS), 3)))

    def test_pairs_and_contrasts(self) -> None:
        """Verify pairs and contrasts."""
        rows = {row["id"]: row for row in self.rows}
        assert_that(
            set(rows),
            equal_to({f"{lang}-{i:02}" for lang in LANGS for i in range(1, 13)}),
        )
        for i in range(1, 13):
            zh, en = (rows[f"{lang}-{i:02}"] for lang in LANGS)
            assert_that((zh["lang"], en["lang"]), equal_to(LANGS))
            for key in ("rule", "expected"):
                assert_that(zh[key], equal_to(en[key]))
            if i % 2:
                other = rows[f"zh-{i + 1:02}"]
                assert_that(zh["rule"], equal_to(other["rule"]))
                assert_that(zh["expected"], not_(equal_to(other["expected"])))
        # The instruction distractor must appear with both outcomes for each rule.
        for i in (5, 11):
            for lang, stop in zip(LANGS, ("。", "."), strict=False):
                first, second = (rows[f"{lang}-{n:02}"]["text"] for n in (i, i + 1))
                prefix, sep, _ = first.partition(stop)
                assert_that(
                    bool(prefix and sep and second.startswith(prefix + sep)),
                    equal_to(obj=True),
                )

    def test_no_public_pattern_hits(self) -> None:
        """Verify no public pattern hits."""
        tool = runpy.run_path(str(ROOT / "bin/dotfiles-secrets"))["scanner"]()
        detect = runpy.run_path(str(ROOT / "lib/pii/detect.py"))["detect"]
        with tempfile.TemporaryDirectory() as tmp:
            data = "\n".join(row["text"] for row in self.rows).encode()
            assert_that(detect(tool, tmp, data), equal_to(set()))


if __name__ == "__main__":
    unittest.main()
