# Copyright (c) 2026 frank30941
"""One offline advisory batch, invoked by the scanner with python -IB."""

import json
import os
import runpy
import sys
import tempfile
from pathlib import Path
from typing import BinaryIO

MAX_BATCH = 32
MAX_TEXT_BYTES = 1024
COMMAND_LENGTH = 2

EVALUATOR = Path(__file__).resolve().parents[1] / "experiments/pii-semantic/evaluate.py"
MODEL = "Intern-Decision-0.8B"
MAX_REQUEST = 256 * 1024  # Includes JSON escaping of 32 KiB of text.


def deny_network(event: str, _args: tuple) -> None:
    # Defense in depth for Python clients, not a sandbox for native code.
    """Reject network access from the inference worker."""
    if event in (
        "socket.connect",
        "socket.sendto",
        "socket.sendmsg",
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "socket.gethostbyaddr",
    ):
        raise PermissionError


class ModelBatchError(Exception):
    """The local evaluator did not produce a complete validated batch."""


def _read_batch(stream: BinaryIO) -> list[str]:
    """Validate size and syntax before loading any model code."""
    raw = stream.read(MAX_REQUEST + 1)
    if len(raw) > MAX_REQUEST:
        raise ValueError
    batch = json.loads(raw.decode("utf-8"))
    if (
        not isinstance(batch, list)
        or not 1 <= len(batch) <= MAX_BATCH
        or any(
            not isinstance(text, str)
            or not 1 <= len(text.encode("utf-8")) <= MAX_TEXT_BYTES
            for text in batch
        )
    ):
        raise ValueError

    return batch


def _validate_label(answer: object) -> str:
    if type(answer) is not str or answer not in ("ALLOW", "REVIEW"):
        raise ValueError
    return answer


def _predict_batch(directory: Path, batch: list[str]) -> bytes:
    """Commit the response only after prediction and snapshot cleanup succeed."""
    try:
        evaluator = runpy.run_path(str(EVALUATOR))
        with tempfile.TemporaryDirectory(prefix="semantic-") as tmp:
            path = evaluator["checked_directory"](directory, MODEL, Path(tmp) / MODEL)
            predict = evaluator["predictor"](MODEL, path, "cpu", reverse=False)
            labels = [_validate_label(predict(text)) for text in batch]
        return json.dumps(labels).encode("ascii") + b"\n"
    except BaseException as exc:
        # The evaluator can exit successfully or raise its own BaseException.
        # Neither constitutes an answer. Keep its diagnostics inside the worker.
        raise ModelBatchError from exc


def main() -> None:
    # Silence native writes and shutdown handlers as well as Python logging.
    """Run the command with the supplied arguments."""
    with os.fdopen(os.dup(1), "wb") as output, Path(os.devnull).open("wb") as sink:
        os.dup2(sink.fileno(), 1)
        os.dup2(sink.fileno(), 2)
        if len(sys.argv) != COMMAND_LENGTH or sys.stdin is None:
            raise ValueError
        directory = Path(sys.argv[1])
        if not directory.is_absolute():
            raise ValueError
        batch = _read_batch(sys.stdin.buffer)
        os.environ.update(
            HF_HUB_OFFLINE="1",
            TRANSFORMERS_OFFLINE="1",
            HF_HUB_DISABLE_TELEMETRY="1",
            HF_HUB_DISABLE_PROGRESS_BARS="1",
        )
        sys.addaudithook(deny_network)
        output.write(_predict_batch(directory, batch))


if __name__ == "__main__":
    try:
        main()
    except (
        ModelBatchError,
        OSError,
        ValueError,
        OverflowError,
        RuntimeError,
        MemoryError,
        KeyboardInterrupt,
    ):
        sys.exit(2)
