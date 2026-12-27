# Copyright (c) 2026 Dotfiles contributors
# ruff: noqa: INP001 - standalone CLI
"""Run a reviewed TLA+ model locally with a pinned TLC, without installing tools."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

JAR_SHA256 = "936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88"
TOOLS = Path.home() / ".local/share/dotfiles/tlc"
EXAMPLE = Path(__file__).resolve().parent / "stock"
VIOLATIONS = {11, 12, 13}
TIMEOUT = 120


class VerificationError(Exception):
    """Invalid local inputs prevent model checking."""


def java_ready(java: Path) -> bool:
    """Check the launcher without executing it."""
    return java.is_absolute() and java.is_file() and os.access(java, os.X_OK)


def jar_ready(jar: Path) -> bool:
    """Verify the pinned artifact at the supplied location."""
    if not jar.is_file():
        return False
    with jar.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == JAR_SHA256


def run(
    java: Path,
    jar: Path,
    spec: Path,
    config: Path,
    modules: list[Path],
) -> tuple[int, str]:
    """Copy only the requested sources into a fresh working directory."""
    if not java_ready(java):
        msg = "Missing Java executable. Supply an absolute --java path."
        raise VerificationError(msg)
    if config.suffix != ".cfg":
        msg = "Expected a .cfg file"
        raise VerificationError(msg)
    with tempfile.TemporaryDirectory(prefix="tlc-") as folder:
        root = Path(folder)
        for source in [spec, *modules]:
            target = root / source.name
            if (
                not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*\.tla", source.name)
                or target.exists()
            ):
                msg = "Expected unique TLA+ module filenames"
                raise VerificationError(msg)
            shutil.copyfile(source, target)
        shutil.copyfile(config, root / "model.cfg")
        shutil.copyfile(jar, root / "tla2tools.jar")
        if not jar_ready(root / "tla2tools.jar"):
            msg = "Unexpected TLC jar checksum"
            raise VerificationError(msg)
        args = [
            str(java),
            "-Xmx512m",
            "-XX:+UseParallelGC",
            "-Duser.home=.",
            "-Djava.io.tmpdir=.",
            "-cp",
            "tla2tools.jar",
            "tlc2.TLC",
            "-workers",
            "1",
            "-fp",
            "0",
            "-config",
            "model.cfg",
            spec.stem,
        ]
        result = subprocess.run(  # noqa: S603
            args,
            cwd=root,
            env={"HOME": folder, "LANG": "en_US.UTF-8"},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=TIMEOUT,
            check=False,
        )
        return result.returncode, result.stdout.decode(errors="replace")


def classify(code: int, output: str) -> int:
    """Distinguish a completed check, a counterexample and a tool failure."""
    if code == 0 and "Model checking completed. No error has been found." in output:
        return 0
    return 1 if code in VIOLATIONS else 2


def main() -> int:
    """Check an explicit spec or reproduce both synthetic variants."""
    if sys.argv[1:] == ["--offline-check"]:
        checks = {
            "Java executable": java_ready(TOOLS / "java"),
            "TLC checksum": jar_ready(TOOLS / "tla2tools.jar"),
        }
        sys.stdout.write(json.dumps(checks) + "\n")
        return int(not all(checks.values()))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--java", type=Path, default=TOOLS / "java")
    parser.add_argument("--jar", type=Path, default=TOOLS / "tla2tools.jar")
    parser.add_argument("--module", type=Path, action="append", default=[])
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("spec", type=Path, nargs="?")
    parser.add_argument("config", type=Path, nargs="?")
    args = parser.parse_args()
    if args.self_test:
        if args.spec or args.config or args.module:
            parser.error("--self-test only accepts tool paths")
        for name, expected in (("Broken", 1), ("Fixed", 0)):
            code, output = run(
                args.java,
                args.jar,
                EXAMPLE / "Stock.tla",
                EXAMPLE / f"{name.lower()}.cfg",
                [],
            )
            sys.stdout.write(f"=== {name} ===\n{output}")
            if classify(code, output) != expected or (
                expected
                and (
                    "Invariant NoOverselling is violated" not in output
                    or "State 5:" not in output
                )
            ):
                sys.stderr.write("Unexpected stock model result\n")
                return 2
        sys.stdout.write("PASS: overselling reproduced and fixed within the model\n")
        return 0
    if not args.spec or not args.config:
        parser.error("Provide SPEC.tla and MODEL.cfg or --self-test")
    code, output = run(args.java, args.jar, args.spec, args.config, args.module)
    sys.stdout.write(output)
    return classify(code, output)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except VerificationError as exc:
        sys.stderr.write(f"{exc}\n")
        sys.exit(2)
    except subprocess.TimeoutExpired:
        sys.stderr.write("TLC timeout. Verification incomplete.\n")
        sys.exit(2)
    except OSError:
        sys.stderr.write(
            "Check Java, TLC jar and model paths. Verification incomplete.\n",
        )
        sys.exit(2)
