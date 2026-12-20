# Copyright (c) 2026 frank30941
"""Verify the semantic model adapter without loading real model weights."""

import json
import runpy
import shutil
import sys
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from hamcrest import assert_that, equal_to

SOURCE = Path(__file__).resolve().parents[2] / "lib/pii/semantic.py"
semantic = runpy.run_path(str(SOURCE))


class SemanticTests(unittest.TestCase):
    """Check inference criteria and model integrity."""

    def test_fixed_decision_schema(self) -> None:
        """Verify fixed decision schema."""
        schema = semantic["questions"]()["privacy"]
        assert_that(set(schema["criteria"]), equal_to({"REVIEW", "ALLOW"}))
        reverse = semantic["questions"](reverse=True)["privacy"]
        assert_that(reverse, equal_to(schema))
        assert_that(list(schema["criteria"]), equal_to(["REVIEW", "ALLOW"]))
        assert_that(
            list(semantic["questions"](reverse=False)["privacy"]["criteria"]),
            equal_to(list(schema["criteria"])),
        )
        assert_that(
            list(reverse["criteria"]),
            equal_to(list(reversed(schema["criteria"]))),
        )
        assert_that(schema["type"], equal_to("choice"))
        schema["criteria"].clear()
        assert_that(len(semantic["questions"]()["privacy"]["criteria"]), equal_to(2))

    def test_predictor_sends_criteria_in_requested_order(self) -> None:
        """Exercise both orderings through the model adapter without loading weights."""
        torch = Mock()
        torch.inference_mode.return_value = lambda function: function
        laya = Mock()
        engine = laya.load.return_value
        engine.predict.return_value = {
            "answers": {
                "privacy": {
                    "choice": "ALLOW",
                    "probabilities": {"REVIEW": 0.1, "ALLOW": 0.9},
                },
            },
        }
        predictor = semantic["predictor"]
        with patch.dict(sys.modules, torch=torch, laya=laya):
            for reverse, order in (
                (False, ["REVIEW", "ALLOW"]),
                (True, ["ALLOW", "REVIEW"]),
            ):
                predict = predictor(
                    "laya-multilingual",
                    SOURCE.parent,
                    "cpu",
                    reverse=reverse,
                )
                assert_that(predict("fixture"), equal_to("ALLOW"))
                questions = engine.predict.call_args.args[1]
                assert_that(list(questions["privacy"]["criteria"]), equal_to(order))

    def test_checked_directory_rejects_modified_source_and_isolates_tokenizer(
        self,
    ) -> None:
        """Verify checked directory rejects modified source and isolates tokenizer."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            shutil.copyfile(SOURCE, root / "semantic.py")
            checked = runpy.run_path(str(root / "semantic.py"))["checked_directory"]
            bundle = root / "bundle"
            bundle.mkdir()
            files = ["tokenizer.json", "inference.py", "model.safetensors"]
            for name in files:
                (bundle / name).write_bytes(b"fixture")
            sums = [sha256(b"fixture").hexdigest() + "  " + name for name in files]
            (root / "models.json").write_text(
                json.dumps({"fixture": {"sha256sums": sums}}),
            )
            copy = checked(bundle, "fixture", root / "copy")
            (copy / "tokenizer.json").write_bytes(b"changed")
            assert_that((bundle / "tokenizer.json").read_bytes(), equal_to(b"fixture"))
            (bundle / "inference.py").write_text("raise AssertionError()")
            with pytest.raises(ValueError, match=r"^$"):
                checked(bundle, "fixture", root / "modified")


if __name__ == "__main__":
    unittest.main()
