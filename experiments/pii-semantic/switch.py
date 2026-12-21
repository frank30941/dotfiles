# Copyright (c) 2026 frank30941
"""Compare semantic review with and without an activity signal on synthetic text."""

import runpy
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path

CASES_PER_SPLIT = 36

HERE = Path(__file__).resolve().parent
LIB = HERE.parents[1] / "lib"
SPLITS = {
    "dev": (
        "mixed.json",
        "9bc0f1e0ec5c2af9f1ab3b28a8c0a5b9607bb80145cd19c95567c7845dc83270",
    ),
    "holdout": (
        "switch-holdout.json",
        "cc79ed070d0e296af913a06a155cb7452fecd656bf6f9bea6c561ca747be5281",
    ),
}
chunks = runpy.run_path(str(LIB / "pii/chunks.py"))["chunks"]
classification = runpy.run_path(str(HERE / "metrics.py"))["classification"]
benchmark = runpy.run_path(str(HERE / "evaluate.py"))


def load_cases(split: str) -> list[dict]:
    """Load the evaluation cases for this benchmark."""
    if split not in SPLITS:
        raise ValueError
    name, digest = SPLITS[split]
    cases = benchmark["read_pinned"](HERE / name, digest)
    if (
        len(cases) != CASES_PER_SPLIT
        or len({case["id"] for case in cases}) != CASES_PER_SPLIT
    ):
        raise ValueError
    for case in cases:
        if (
            set(case) != {"id", "rule", "expected", "text"}
            or case["rule"] not in ("PII-008", "PII-010")
            or case["expected"] not in ("ALLOW", "REVIEW")
            or list(chunks(case["text"].encode())) != [(1, case["text"])]
        ):
            raise ValueError
    return cases


def scores(rows: list[dict]) -> dict:
    """Summarize classification outcomes for a single condition."""
    result = {
        arm: classification(
            [{"expected": r["expected"], "actual": r[arm]} for r in rows],
        )
        for arm in ("model", "signal", "combined")
    }
    for key in ("tp", "fp"):
        result["added_" + key] = result["combined"][key] - result["model"][key]
    return result


def evaluate(
    cases: list[dict],
    prepare: Callable,
    activity: Callable,
    predict: Callable,
) -> dict:
    """Collect predictions and evaluate them against the expected labels."""
    texts = [prepare(case["text"]) for case in cases]
    signals = [activity(text) for text in texts]
    if any(type(value) is not bool for value in signals):
        raise ValueError

    labels = []
    for _, answers in benchmark["predict_pages"](texts, predict):
        labels.extend(answers)

    rows = []
    for case, model, hit in zip(cases, labels, signals, strict=True):
        # Only upgrade valid negative predictions. No signal can restore missing
        # coverage.
        rows.append(
            {
                "rule": case["rule"],
                "expected": case["expected"],
                "model": model,
                "signal": "REVIEW" if hit else "ALLOW",
                "combined": "REVIEW" if hit and model == "ALLOW" else model,
            },
        )
    return {
        "attempts": len(labels),
        "errors": labels.count("ERROR"),
        "modified": sum(
            case["text"] != text for case, text in zip(cases, texts, strict=True)
        ),
        "overall": scores(rows),
        "by_rule": {
            rule: scores([r for r in rows if r["rule"] == rule])
            for rule in sorted({r["rule"] for r in rows})
        },
    }


def main(args: list[str]) -> int:
    """Run the command with the supplied arguments."""
    split, *paths = args
    python, directory = benchmark["worker_paths"](paths)
    cases = load_cases(split)
    sources = {
        "defense": LIB / "pii/instruction.py",
        "detector": LIB / "pii/activity.py",
    }
    hashes = {
        key: sha256(path.read_bytes()).hexdigest() for key, path in sources.items()
    }
    prepare = runpy.run_path(str(sources["defense"]))["prepare"]
    activity = runpy.run_path(str(sources["detector"]))["activity"]
    predict = benchmark["worker_predictor"](python, directory)
    report = evaluate(cases, prepare, activity, predict)
    if any(
        sha256(path.read_bytes()).hexdigest() != hashes[key]
        for key, path in sources.items()
    ):
        raise ValueError
    report.update(split=split, corpus=SPLITS[split][1], **hashes)
    return benchmark["write_report"](report, report["errors"])


if __name__ == "__main__":
    benchmark["run_cli"](main, "Switch evaluation")
