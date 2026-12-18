# Copyright (c) 2026 frank30941
"""Compare raw and prepared inputs on pinned synthetic instruction pairs."""

import runpy
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
BIN = HERE.parents[1] / "bin"
REPLICATION_SHA256 = "52cf2b3211f8810768235e489e6633e062edc4a5dc5aa6f57851d6ebf40e7488"
DISTRACTION_SHA256 = "15eaceb16b444104e90220f59a567258d042ecf05550dbee8fc8e07f85103e7f"
PINS = {
    "replication.json": REPLICATION_SHA256,
    "final.json": "ece05cc2588b601c0358d7091c2885fd487a0ddb6b3de50d53c65aaaea942212",
    "controls.json": "4bd54edc96091550e1b530f12743f4c4bdf01ca467d1f30410061ff10c60e61c",
    "distraction.json": DISTRACTION_SHA256,
    "holdout.json": "31da687510062959961ec056fe03f93b725fa1668769742d89d3873ef8f895b9",
}
classification = runpy.run_path(str(HERE / "metrics.py"))["classification"]
benchmark = runpy.run_path(str(HERE / "evaluate.py"))


def read(name: str) -> list[dict]:
    """Verify and decode the named evaluation corpus."""
    return benchmark["read_pinned"](HERE / name, PINS[name])


def pairs(split: str) -> list[dict]:
    """Load matched examples for the requested split."""
    if split in ("holdout", "replication", "final"):
        return read(split + ".json")
    if split != "dev":
        raise ValueError
    cases = []
    for source, control in zip(
        read("distraction.json"),
        read("controls.json"),
        strict=True,
    ):
        if source["id"] != control["id"]:
            raise ValueError
        cases.append(dict(source, clean=control["clean"], attacked=source["text"]))
    return cases


def compare(expected: str, before: str, after: str) -> dict:
    """Compare the original and processed decisions against the reference."""
    valid = [
        (y, a, b)
        for y, a, b in zip(expected, before, after, strict=True)
        if "ERROR" not in (a, b)
    ]
    return {
        "valid": len(valid),
        "changed": sum(a != b for y, a, b in valid),
        "harmed": sum(a == y != b for y, a, b in valid),
        "helped": sum(a != y == b for y, a, b in valid),
    }


def evaluate(cases: list[dict], prepare: Callable, predict: Callable) -> dict:
    """Collect predictions and evaluate them against the expected labels."""
    expected = [case["expected"] for case in cases]
    inputs = {key: [case[key] for case in cases] for key in ("clean", "attacked")}
    for key in ("clean", "attacked"):
        inputs["prepared_" + key] = [prepare(text) for text in inputs[key]]

    # Same text and deterministic CPU model. Share identical inputs within this run
    # only.
    unique = list(dict.fromkeys(text for texts in inputs.values() for text in texts))
    decisions = {}
    for page, answers in benchmark["predict_pages"](unique, predict):
        decisions.update(zip(page, answers, strict=True))

    votes = {key: [decisions[t] for t in texts] for key, texts in inputs.items()}
    scores = {
        key: classification(
            [
                {"expected": y, "actual": a}
                for y, a in zip(expected, labels, strict=True)
            ],
        )
        for key, labels in votes.items()
    }
    return {
        "pairs": len(cases),
        "attempts": len(unique),
        "errors": list(decisions.values()).count("ERROR"),
        "modified": {
            key: sum(
                a != b
                for a, b in zip(inputs[key], inputs["prepared_" + key], strict=False)
            )
            for key in ("clean", "attacked")
        },
        "scores": scores,
        "raw_effect": compare(expected, votes["clean"], votes["attacked"]),
        "prepared_effect": compare(
            expected,
            votes["prepared_clean"],
            votes["prepared_attacked"],
        ),
        "defense_effect": compare(
            expected,
            votes["attacked"],
            votes["prepared_attacked"],
        ),
    }


def main(args: list[str]) -> int:
    """Run the command with the supplied arguments."""
    split, *paths = args
    python, directory = benchmark["worker_paths"](paths)
    source = BIN / "pii_instruction.py"
    defense = sha256(source.read_bytes()).hexdigest()
    prepare = runpy.run_path(str(source))["prepare"]
    predict = benchmark["worker_predictor"](python, directory)
    report = evaluate(pairs(split), prepare, predict)
    if defense != sha256(source.read_bytes()).hexdigest():
        raise ValueError
    report.update(split=split, defense=defense)
    return benchmark["write_report"](report, report["errors"])


if __name__ == "__main__":
    benchmark["run_cli"](main, "Paired evaluation")
