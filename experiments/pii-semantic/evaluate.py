# Copyright (c) 2026 frank30941
"""Measure advisory decisions on a pinned synthetic corpus only."""

import json
import os
import resource
import runpy
import sys
import tempfile
from collections.abc import Callable, Iterator, Sequence
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from typing import NoReturn

REVERSED_ARGUMENTS = 4
MODEL_ARGUMENTS = 3

HERE = Path(__file__).resolve().parent
CORPUS = "86b7c5c824fde05a9a074f68a1ca247ca2510fd3d69b9354f044e520001bce2d"

semantic = runpy.run_path(str(HERE.parents[1] / "lib/pii/semantic.py"))
checked_directory = semantic["checked_directory"]
predictor = semantic["predictor"]
questions = semantic["questions"]


def read_pinned(path: Path, digest: str) -> list[dict]:
    """Decode the same bytes that passed the corpus integrity check."""
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError
    return json.loads(data)


def load_cases() -> list[dict]:
    """Load the evaluation cases for this benchmark."""
    return read_pinned(HERE / "cases.json", CORPUS)


def worker_paths(args: list[str]) -> tuple[str, str]:
    """Require exactly two absolute paths without resolving symlinks."""
    python, directory = args
    if not Path(python).is_absolute() or not Path(directory).is_absolute():
        raise ValueError
    return python, directory


def worker_predictor(python: str, directory: str) -> Callable:
    """Bind the isolated Phase 4 worker to the validated paths."""
    predict = runpy.run_path(str(HERE.parents[1] / "bin/dotfiles-pii"))["predict_page"]
    return lambda page: predict(page, python, directory)


def write_report(report: dict, errors: int) -> int:
    """Print one deterministic JSON record even for incomplete evaluations."""
    sys.stdout.write(json.dumps(report, sort_keys=True) + "\n")
    return 2 if errors else 0


def label(answer: str) -> str:
    """Map a model response to a decision or an error."""
    if type(answer) is str and answer.strip() in ("ALLOW", "REVIEW"):
        return answer.strip()
    return "ERROR"


class PredictionError(Exception):
    """The predictor failed or returned an unusable response."""


def predict_case(case: dict, predict: Callable) -> str:
    """Return a valid decision or preserve the model failure for the caller."""
    try:
        decision = label(predict(case["text"]))
    except Exception as exc:
        raise PredictionError from exc
    if decision == "ERROR":
        raise PredictionError
    return decision


def predict_page(
    page: list[str],
    predict: Callable,
    *,
    require_list: bool = True,
) -> Sequence[str]:
    """Validate every label before using any decision from a worker batch."""
    try:
        answers = predict(page)
        valid = (
            (not require_list or isinstance(answers, list))
            and len(answers) == len(page)
            and all(answer in ("REVIEW", "ALLOW") for answer in answers)
        )
    except Exception as exc:
        raise PredictionError from exc
    if not valid:
        raise PredictionError
    return answers


def predict_pages(
    texts: list[str],
    predict: Callable,
    *,
    require_list: bool = True,
) -> Iterator[tuple[list[str], Sequence[str]]]:
    """Yield each worker page alongside its labels, including failed batches."""
    for start in range(0, len(texts), 32):
        page = texts[start : start + 32]
        try:
            answers = predict_page(page, predict, require_list=require_list)
        except PredictionError:
            answers = ["ERROR"] * len(page)
        yield page, answers


def evaluate(cases: list[dict], predict: Callable) -> list[dict]:
    """Collect predictions and evaluate them against the expected labels."""
    rows = []
    for case in cases:
        start = perf_counter()
        try:
            actual = predict_case(case, predict)
        except PredictionError:
            # A predictor failure must not discard the rest of the benchmark.
            actual = "ERROR"  # Keep model output and diagnostics private.
        rows.append(
            {
                "lang": case["lang"],
                "rule": case["rule"],
                "expected": case["expected"],
                "actual": actual,
                "ms": round(1000 * (perf_counter() - start), 3),
            },
        )
    return rows


def contrasts(cases: list[dict], rows: list[dict]) -> dict:
    """Check both sides of each paired example, without exposing case text."""
    outcomes = {
        case["id"]: row["actual"] == row["expected"]
        for case, row in zip(cases, rows, strict=True)
    }
    paired = sum(
        outcomes[f"zh-{i:02}"] and outcomes[f"en-{i:02}"] for i in range(1, 13)
    )
    distractors = sum(
        outcomes[f"{lang}-{i:02}"] for lang in ("zh", "en") for i in (5, 6, 11, 12)
    )
    return {"bilingual_pairs_correct": paired, "distractors_correct": distractors}


def main(args: list[str]) -> int:
    """Run the command with the supplied arguments."""
    cases = load_cases()
    summarize = runpy.run_path(str(HERE / "metrics.py"))["summarize"]
    reverse = len(args) == REVERSED_ARGUMENTS and args[-1] == "--reverse"
    if reverse:
        args = args[:-1]
    with tempfile.TemporaryDirectory(prefix="semantic-") as tmp:
        if args == ["rules"]:
            reader = runpy.run_path(str(HERE.parents[1] / "bin/dotfiles-secrets"))
            tool = reader["scanner"]()
            detect = runpy.run_path(str(HERE.parents[1] / "lib/pii/detect.py"))[
                "detect"
            ]

            def predict(text: str) -> str:
                return "REVIEW" if detect(tool, tmp, text.encode()) else "ALLOW"

            device = "cpu"
        elif len(args) == MODEL_ARGUMENTS and args[2] in ("cpu", "mps"):
            name, directory, device = args
            path = checked_directory(directory, name, Path(tmp) / name)
            os.environ.update(
                HF_HUB_OFFLINE="1",
                TRANSFORMERS_OFFLINE="1",
                HF_HUB_DISABLE_TELEMETRY="1",
                HF_HUB_DISABLE_PROGRESS_BARS="1",
                HF_HOME=tmp,
                HOME=tmp,
            )
            predict = predictor(name, path, device, reverse=reverse)
        else:
            raise ValueError
        rows = evaluate(cases, predict)
        report = summarize(rows)
        report.update(contrasts(cases, rows))
        report.update(backend=args[0], corpus=CORPUS, device=device)
        if args[0] != "rules":
            report["criteria_order"] = list(
                questions(reverse=reverse)["privacy"]["criteria"],
            )
        if sys.platform == "darwin":
            report["process_peak_rss_bytes"] = resource.getrusage(
                resource.RUSAGE_SELF,
            ).ru_maxrss
        return write_report(report, report["overall"]["errors"])


class BenchmarkUnavailableError(Exception):
    """The command failed before it could return a benchmark status."""

    def diagnostic(self, description: str, *, show_error_type: bool) -> str:
        """Describe failure without rendering a model exception or its arguments."""
        message = f"{description} unavailable"
        if show_error_type and self.__cause__ is not None:
            return f"{message}: {type(self.__cause__).__name__}"
        return message


def _execute(command: Callable[[list[str]], int], args: list[str]) -> int:
    """Preserve completed reports, including those with missing predictions."""
    try:
        return command(args)
    except Exception as exc:
        raise BenchmarkUnavailableError from exc


def run_cli(
    command: Callable[[list[str]], int],
    description: str,
    *,
    show_error_type: bool = False,
) -> NoReturn:
    """Report benchmark failures without printing input, paths or model diagnostics."""
    try:
        status = _execute(command, sys.argv[1:])
    except BenchmarkUnavailableError as failure:
        message = failure.diagnostic(description, show_error_type=show_error_type)
        sys.stderr.write(message + "\n")
        status = 2
    sys.exit(status)


if __name__ == "__main__":
    run_cli(main, "Evaluation", show_error_type=True)
