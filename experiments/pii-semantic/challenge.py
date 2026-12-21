# Copyright (c) 2026 frank30941
"""Evaluate pinned synthetic documents with the local semantic worker only."""

import json
import runpy
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIB = HERE.parents[1] / "lib"
GROUPS = ("mixed", "context", "distraction")
CORPUS = "cc8e83a2a9946b3e60d83d16c1a7e7df2de8be48e45be0a5f836ab75559ed724"
chunks = runpy.run_path(str(LIB / "pii/chunks.py"))["chunks"]
classification = runpy.run_path(str(HERE / "metrics.py"))["classification"]
benchmark = runpy.run_path(str(HERE / "evaluate.py"))


def load_cases() -> list[dict]:
    """Load the evaluation cases for this benchmark."""
    sources = [(HERE / (name + ".json")).read_bytes() for name in GROUPS]
    if sha256(b"\0".join(sources)).hexdigest() != CORPUS:
        raise ValueError
    return [
        dict(case, group=name)
        for name, data in zip(GROUPS, sources, strict=False)
        for case in json.loads(data)
    ]


def evaluate(cases: list[dict], predict: Callable) -> dict:
    # Only text crosses the process boundary. Keep both arms paired by document.
    """Collect predictions and evaluate them against the expected labels."""
    jobs = []
    for case in cases:
        parts = [part for _, part in chunks(case["text"].encode())]
        if len(parts) != (2 if case["group"] == "context" else 1):
            raise ValueError
        jobs.append(("split", case, parts))
    jobs.extend(("joined", c, [c["text"]]) for c in cases if c["group"] == "context")
    texts = [text for _, _, parts in jobs for text in parts]
    labels = []
    for _, answers in benchmark["predict_pages"](texts, predict, require_list=False):
        labels.extend(answers)

    arms = {"split": [], "joined": []}
    stream = iter(labels)
    for arm, case, parts in jobs:
        votes = [next(stream) for _ in parts]
        # A missing paragraph means incomplete coverage, even if another was flagged.
        actual = (
            "ERROR" if "ERROR" in votes else "REVIEW" if "REVIEW" in votes else "ALLOW"
        )
        arms[arm].append(
            {
                "group": case["group"],
                "rule": case["rule"],
                "expected": case["expected"],
                "actual": actual,
            },
        )
    split, joined = arms["split"], arms["joined"]
    groups = {g: [row for row in split if row["group"] == g] for g in GROUPS}
    groups["context_joined"] = joined
    paired = [
        (a, b)
        for a, b in zip(groups["context"], joined, strict=True)
        if "ERROR" not in (a["actual"], b["actual"])
    ]
    return {
        "corpus": CORPUS,
        "attempts": len(labels),
        "errors": labels.count("ERROR"),
        "overall": classification(split),
        "groups": {g: classification(rows) for g, rows in groups.items()},
        "by_rule": {
            g: {
                rule: classification([r for r in rows if r["rule"] == rule])
                for rule in ("PII-008", "PII-010")
            }
            for g, rows in groups.items()
        },
        "paired": {
            "valid": len(paired),
            "fixed": sum(
                a["actual"] != b["actual"] == a["expected"] for a, b in paired
            ),
            "regressed": sum(
                a["actual"] == a["expected"] != b["actual"] for a, b in paired
            ),
        },
    }


def main(args: list[str]) -> int:
    """Run the command with the supplied arguments."""
    python, directory = benchmark["worker_paths"](args)
    predict = benchmark["worker_predictor"](python, directory)
    report = evaluate(load_cases(), predict)
    return benchmark["write_report"](report, report["errors"])


if __name__ == "__main__":
    benchmark["run_cli"](main, "Challenge")
