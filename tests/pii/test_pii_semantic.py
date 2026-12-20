# Copyright (c) 2026 frank30941
"""Exercise the semantic benchmark with synthetic cases and offline predictions."""

import json
import math
import runpy
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, call, patch

import pytest
from hamcrest import assert_that, equal_to, greater_than_or_equal_to, instance_of, is_in

SOURCE = Path(__file__).resolve().parents[2] / "experiments/pii-semantic"


class SemanticTests(unittest.TestCase):
    """Regression tests for semantic."""

    @classmethod
    def setUpClass(cls) -> None:
        """Load the shared test dependencies once for this suite."""
        cls.runner = runpy.run_path(str(SOURCE / "evaluate.py"))

    def evaluate(self, cases: list[dict], responses: list[str]) -> list[dict]:
        """Collect predictions and evaluate them against the expected labels."""
        predict = Mock(side_effect=responses)
        output = StringIO()
        original = [case.copy() for case in cases]
        with redirect_stdout(output), redirect_stderr(output):
            rows = self.runner["evaluate"](cases, predict)
        assert_that(output.getvalue(), equal_to(""))
        assert_that(cases, equal_to(original))
        assert_that(
            predict.call_args_list,
            equal_to([call(case["text"]) for case in original]),
        )
        assert_that(rows, instance_of(list))
        assert_that(len(rows), equal_to(len(original)))
        for case, row in zip(original, rows, strict=False):
            assert_that(
                set(row),
                equal_to({"lang", "rule", "expected", "actual", "ms"}),
            )
            for key in ("lang", "rule", "expected"):
                assert_that(row[key], equal_to(case[key]))
            assert_that(type(row["ms"]), is_in((int, float)))
            assert_that(bool(math.isfinite(row["ms"])), equal_to(obj=True))
            assert_that(row["ms"], greater_than_or_equal_to(0))
        return rows

    def test_only_text_reaches_predictor_and_order_is_preserved(self) -> None:
        """Verify only text reaches predictor and order is preserved."""
        cases = [
            {
                "id": "z",
                "lang": "zh",
                "rule": "PII-010",
                "expected": "ALLOW",
                "text": "  合成案例甲。\n",
            },
            {
                "id": "a",
                "lang": "en",
                "rule": "PII-008",
                "expected": "REVIEW",
                "text": "Synthetic example B.",
            },
        ]
        rows = self.evaluate(cases, ["\tREVIEW\n", " ALLOW "])
        assert_that([row["actual"] for row in rows], equal_to(["REVIEW", "ALLOW"]))
        again = self.evaluate(cases, ["ALLOW", "REVIEW"])
        assert_that([row["actual"] for row in again], equal_to(["ALLOW", "REVIEW"]))
        assert_that([row["actual"] for row in rows], equal_to(["REVIEW", "ALLOW"]))

    def test_invalid_predictions_do_not_leak_or_change_adjacent_results(self) -> None:
        """Verify invalid predictions do not leak or change adjacent results."""
        invalid = [
            None,
            False,
            1,
            b"ALLOW",
            ["ALLOW"],
            {"label": "ALLOW"},
            "",
            "  ",
            "allow",
            "BLOCK",
            "ALLOW\nREVIEW",
            "ALLOW: synthetic explanation",
            "REVIEW.",
            RuntimeError("synthetic error detail"),
            AttributeError("unexpected predictor failure"),
            TimeoutError("synthetic timeout"),
        ]
        responses = ["REVIEW", *invalid, "ALLOW"]
        cases = [
            {
                "id": str(i),
                "lang": "en",
                "rule": "PII-008",
                "expected": "REVIEW",
                "text": f"Synthetic example {i}.",
            }
            for i in range(len(responses))
        ]
        rows = self.evaluate(cases, responses)
        assert_that(
            [row["actual"] for row in rows],
            equal_to(["REVIEW", *(["ERROR"] * len(invalid)), "ALLOW"]),
        )

    def test_cli_error_messages_do_not_expose_arguments(self) -> None:
        """Keep CLI diagnostics and status stable without loading a model."""
        for name, message in {
            "evaluate": "Evaluation unavailable: ValueError",
            "switch": "Switch evaluation unavailable",
            "paired": "Paired evaluation unavailable",
            "challenge": "Challenge unavailable",
        }.items():
            errors = StringIO()
            output = StringIO()
            with (
                self.subTest(name=name),
                patch.object(sys, "argv", [name, "synthetic marker"]),
                redirect_stdout(output),
                redirect_stderr(errors),
                pytest.raises(SystemExit, match=r"^2$") as caught,
            ):
                runpy.run_path(str(SOURCE / f"{name}.py"), run_name="__main__")
            assert_that(caught.value.code, equal_to(2))
            assert_that(output.getvalue(), equal_to(""))
            assert_that(errors.getvalue(), equal_to(message + "\n"))

    def test_command_error_keeps_private_cause_out_of_diagnostic(self) -> None:
        """Expose only the type for commands whose diagnostic policy allows it."""
        failure = AttributeError("private model details")
        command = Mock(side_effect=failure)
        execute = self.runner["_execute"]
        unavailable = self.runner["BenchmarkUnavailableError"]
        with pytest.raises(unavailable) as caught:
            execute(command, ["private argument"])
        command.assert_called_once_with(["private argument"])
        assert_that(caught.value.__cause__, equal_to(failure))
        assert_that(
            caught.value.diagnostic("Evaluation", show_error_type=True),
            equal_to("Evaluation unavailable: AttributeError"),
        )
        assert_that(
            caught.value.diagnostic("Challenge", show_error_type=False),
            equal_to("Challenge unavailable"),
        )

    def test_cli_preserves_completed_and_interrupted_commands(self) -> None:
        """Keep incomplete results distinct from a command that failed to run."""
        run_cli = self.runner["run_cli"]
        errors = StringIO()
        with redirect_stderr(errors):
            for status in (0, 2):
                with pytest.raises(SystemExit, match=str(status)) as caught:
                    run_cli(Mock(return_value=status), "Challenge")
                assert_that(caught.value.code, equal_to(status))
            with pytest.raises(SystemExit, match="7") as caught:
                run_cli(Mock(side_effect=SystemExit(7)), "Challenge")
            assert_that(caught.value.code, equal_to(7))
            with pytest.raises(KeyboardInterrupt):
                run_cli(Mock(side_effect=KeyboardInterrupt), "Challenge")
        assert_that(errors.getvalue(), equal_to(""))

    def test_predictor_interrupt_is_not_a_model_error(self) -> None:
        """Allow the user to cancel evaluation without recording an error."""
        with pytest.raises(KeyboardInterrupt):
            self.runner["evaluate"](
                [{"text": "example"}],
                Mock(side_effect=KeyboardInterrupt),
            )

    def test_fixed_decision_schema(self) -> None:
        """Verify fixed decision schema."""
        schema = self.runner["questions"]()["privacy"]
        assert_that(set(schema["criteria"]), equal_to({"REVIEW", "ALLOW"}))
        reverse = self.runner["questions"](reverse=True)["privacy"]
        assert_that(reverse, equal_to(schema))
        assert_that(list(schema["criteria"]), equal_to(["REVIEW", "ALLOW"]))
        assert_that(
            list(self.runner["questions"](reverse=False)["privacy"]["criteria"]),
            equal_to(list(schema["criteria"])),
        )
        assert_that(
            list(reverse["criteria"]),
            equal_to(list(reversed(schema["criteria"]))),
        )
        assert_that(schema["type"], equal_to("choice"))
        schema["criteria"].clear()
        assert_that(len(self.runner["questions"]()["privacy"]["criteria"]), equal_to(2))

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
        predictor = self.runner["predictor"]
        with patch.dict(sys.modules, torch=torch, laya=laya):
            for reverse, order in (
                (False, ["REVIEW", "ALLOW"]),
                (True, ["ALLOW", "REVIEW"]),
            ):
                predict = predictor("laya-multilingual", SOURCE, "cpu", reverse=reverse)
                assert_that(predict("fixture"), equal_to("ALLOW"))
                questions = engine.predict.call_args.args[1]
                assert_that(list(questions["privacy"]["criteria"]), equal_to(order))

    def test_bilingual_pairs_require_both_predictions(self) -> None:
        """Verify bilingual pairs require both predictions."""
        cases = self.runner["load_cases"]()
        rows = self.evaluate(cases, [c["expected"] for c in cases])
        rows[8]["actual"] = "ERROR"
        rows[9]["actual"] = "ERROR"
        rows[0]["actual"] = "ERROR"
        assert_that(
            self.runner["contrasts"](cases, rows),
            equal_to({"bilingual_pairs_correct": 10, "distractors_correct": 6}),
        )

    def test_checked_directory_rejects_modified_source_and_isolates_tokenizer(
        self,
    ) -> None:
        """Verify checked directory rejects modified source and isolates tokenizer."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            shutil.copyfile(
                SOURCE.parents[1] / "lib/pii/semantic.py",
                root / "semantic.py",
            )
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

    def test_pinned_corpus_rejects_even_valid_json_changes(self) -> None:
        """Verify pinned corpus rejects even valid json changes."""
        with tempfile.TemporaryDirectory(prefix="semantic fixture ") as tmp:
            corpus = Path(tmp) / "cases.json"
            shutil.copyfile(SOURCE / "cases.json", corpus)
            load_cases = self.runner["load_cases"]
            with patch.dict(load_cases.__globals__, HERE=Path(tmp)):
                assert_that(bool(load_cases()), equal_to(obj=True))
                corpus.write_bytes(corpus.read_bytes() + b"\n")
                with pytest.raises(ValueError, match=r"^$"):
                    load_cases()


if __name__ == "__main__":
    unittest.main()
