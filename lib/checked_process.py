# Copyright (c) 2026 frank30941
"""Validate command vectors before handing them to a subprocess operation."""

import os
import re
import runpy
import stat
import subprocess
import tomllib
from collections.abc import Callable
from functools import cache, lru_cache, partial
from hashlib import file_digest, sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_NIX_INSTANTIATE = "/nix/var/nix/profiles/default/bin/nix-instantiate"
_ALLOWED_OPTIONS = frozenset(
    {
        "capture_output",
        "cwd",
        "encoding",
        "env",
        "errors",
        "input",
        "stderr",
        "stdin",
        "stdout",
        "text",
        "timeout",
        "universal_newlines",
    },
)


def _validate(argv: list | tuple, options: dict) -> list[str | bytes]:
    """Validate the exact vector that will be passed to the operating system."""
    if not isinstance(argv, (list, tuple)) or not argv:
        msg = "expected a nonempty argument vector"
        raise ValueError(msg)
    if not options.keys() <= _ALLOWED_OPTIONS:
        msg = "process launch overrides are forbidden"
        raise ValueError(msg)
    command = [os.fspath(arg) for arg in argv]
    if not Path(os.fsdecode(command[0])).is_absolute() or any(
        b"\0" in os.fsencode(arg) for arg in command
    ):
        msg = "expected an absolute executable and NUL-free arguments"
        raise ValueError(msg)
    return command


@cache
def _policy(module: str) -> dict:
    return runpy.run_path(str(ROOT / "lib" / module))


def _validate_tool(argv: list[str], options: dict) -> None:
    if argv[0] == "/usr/bin/git":
        _policy("git_commands.py")["validate_git"](argv[1:], data=options.get("input"))
    else:
        _policy("tool_commands.py")["validate_command"](argv)


def _validate_nexus(
    argv: list[str],
    _options: dict,
    *,
    scheduled: bool = False,
) -> None:
    _policy("gitnexus/commands.py")["validate_command"](argv, scheduled=scheduled)


FINDINGS_EXIT_CODE = 42
BINARY_SHA256 = "ba52fb1bfabbcde42f032afad3d6e0b19dff8ed105229a16e7caa338bbc0e84f"
CONFIG_SHA256 = "017c3e234656a5787926473c050991ec68a8c91bc7f1055cf69817b81cbe16b5"
PII_CONFIG = ROOT / "config/privacy/gitleaks-pii.toml"


def _identity(info: os.stat_result) -> tuple[int, ...]:
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


@lru_cache(maxsize=1)
def _binary_digest(path: Path, identity: tuple[int, ...]) -> str:
    # Avoid hashing the same installed binary for every scanned file.
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
        if _identity(os.fstat(stream.fileno())) != identity:
            raise ValueError
        return digest


def scanner_path() -> Path:
    """Locate and authenticate the pinned executable before every launch."""
    pin = ROOT / "config/mise/gitleaks/mise.toml"
    version = tomllib.loads(pin.read_text())["tools"]["github:gitleaks/gitleaks"][
        "version"
    ]
    if not isinstance(version, str) or not re.fullmatch(
        r"[0-9]+\.[0-9]+\.[0-9]+",
        version,
    ):
        msg = "Unsupported scanner version"
        raise ValueError(msg)
    binary = (
        Path.home()
        / ".local/share/dotfiles/mise-gitleaks/installs/github-gitleaks-gitleaks"
        / version
        / "gitleaks"
    )
    info = binary.stat()
    if (
        not stat.S_ISREG(info.st_mode)
        or _binary_digest(binary, _identity(info)) != BINARY_SHA256
    ):
        raise ValueError
    return binary


def scanner_command(tool: Path, *, pii: bool) -> list[str]:
    """Build the complete stdin command for one of the two reviewed modes."""
    config = ["--config", str(PII_CONFIG)] if pii else []
    depths = [] if pii else ["--max-decode-depth=5", "--max-archive-depth=3"]
    return [
        str(tool),
        "stdin",
        *config,
        "--no-banner",
        "--no-color",
        "--log-level=error",
        "--ignore-gitleaks-allow",
        *depths,
        "--redact=100",
        f"--exit-code={FINDINGS_EXIT_CODE}",
        "--report-format=json",
        "--report-path=-",
    ]


def _validate_scanner(argv: list[str], _options: dict) -> None:
    binary = scanner_path()
    if argv == scanner_command(binary, pii=True):
        if (
            PII_CONFIG.resolve() != PII_CONFIG
            or sha256(PII_CONFIG.read_bytes()).hexdigest() != CONFIG_SHA256
        ):
            raise ValueError
    elif argv != scanner_command(binary, pii=False):
        msg = "Unsupported scanner command"
        raise ValueError(msg)


def _command(argv: list[str], options: dict) -> list[str] | None:
    """Apply cwd or binary stdin conventions only after policy validation."""
    if "cwd" not in options:
        if argv == ["/usr/bin/git", "-C", str(ROOT), "status", "--porcelain=v1"]:
            options["cwd"] = str(ROOT)
            return [argv[0], *argv[3:]]
        if argv == [
            _NIX_INSTANTIATE,
            "--eval",
            "--strict",
            "--json",
            str(ROOT / "nix/homebrew-manifest.nix"),
        ]:
            options["cwd"] = ROOT
            return [*argv[:-1], "nix/homebrew-manifest.nix"]
    if not options.keys() <= {
        "cwd",
        "env",
        "stdout",
        "stderr",
        "timeout",
        "capture_output",
    }:
        return None
    match argv:
        case ["/usr/bin/git", "add" | "rm", *_, "--", path]:
            suffix = ["--pathspec-from-file=-", "--pathspec-file-nul"]
        case ["/usr/bin/git", "update-index", "--force-remove", "--", path]:
            suffix = ["-z", "--stdin"]
        case _:
            return None
    options["input"] = os.fsencode(path) + b"\0"
    return [*argv[:-2], *suffix]


class ProcessRunner:
    """Validate requests before applying a tool's stdin or cwd convention."""

    def __init__(
        self,
        validate: Callable[[list[str], dict], None],
    ) -> None:
        """Bind one policy for both argument and input validation."""
        self.validate = validate

    def run_process(
        self,
        argv: list | tuple,
        /,
        *,
        check: bool = False,
        **options: object,
    ) -> subprocess.CompletedProcess:
        """Run a trusted program with a validated argument vector."""
        original = _validate(argv, options)
        decoded = [os.fsdecode(arg) for arg in original]
        request = options.copy()
        if self.validate(decoded.copy(), request) is not None or request != options:
            msg = "policy overrides are forbidden"
            raise ValueError(msg)
        command = _command(decoded, options) or original
        # Keep the checkout path in Git and Nix diagnostics when moved to cwd.
        moved_to_cwd = "cwd" in options and "cwd" not in request
        try:
            # Tool policies validate argv before fixed cwd or stdin transformations.
            result = subprocess.run(command, check=check, shell=False, **options)  # noqa: S603
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            if moved_to_cwd:
                error.cmd = original
            raise
        if moved_to_cwd:
            result.args = original
        return result

    def check_output(self, argv: list | tuple, /, **options: object) -> bytes | str:
        """Capture output and raise CalledProcessError on nonzero status."""
        for key in ("stdout", "check"):
            if key in options:
                msg = f"{key} argument not allowed, it will be overridden."
                raise ValueError(msg)
        # Preserve check_output's EOF semantics without consuming hook stdin.
        if "input" in options and options["input"] is None:
            text_flags = ("text", "encoding", "errors", "universal_newlines")
            options["input"] = "" if any(options.get(k) for k in text_flags) else b""
        return self.run_process(
            argv,
            check=True,
            stdout=subprocess.PIPE,
            **options,
        ).stdout


tools = ProcessRunner(_validate_tool)
run_process = tools.run_process
check_output = tools.check_output
nexus = ProcessRunner(_validate_nexus)
scheduled_nexus = ProcessRunner(partial(_validate_nexus, scheduled=True))
scan = ProcessRunner(_validate_scanner).run_process


def run_worker(
    python: Path,
    directory: Path,
    **options: object,
) -> subprocess.CompletedProcess:
    """Use the operator-selected interpreter only for this isolated worker."""
    command = (python, "-IB", ROOT / "bin/pii_semantic_worker.py", directory)

    def validate(argv: list[str], _options: dict) -> None:
        if not directory.is_absolute() or argv != [str(arg) for arg in command]:
            msg = "Unsupported worker command"
            raise ValueError(msg)

    return ProcessRunner(validate).run_process(command, **options)
