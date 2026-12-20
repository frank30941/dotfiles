# Copyright (c) 2026 frank30941
"""Exercise command validation and captured output using an isolated interpreter."""

import runpy
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from hamcrest import assert_that, equal_to, same_instance

process = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "lib/checked_process.py"),
)


fixtures = runpy.run_path(str(Path(__file__).with_name("fixture_process.py")))
EXIT = "import sys; print('out'); print('err', file=sys.stderr); sys.exit(7)"


@pytest.mark.parametrize(
    ("argv", "options"),
    [
        ([], {}),
        ("/usr/bin/git status", {}),
        (["git", "status"], {}),
        ([Path("bin/tool")], {}),
        (["/usr/bin/git", b"bad\0data"], {}),
        (["/usr/bin/git"], {"shell": True}),
        (["/usr/bin/git"], {"executable": "/bin/sh"}),
        (["/usr/bin/git"], {"preexec_fn": str}),
        (["/usr/bin/git"], {"args": ["/bin/sh"]}),
    ],
)
@pytest.mark.parametrize("name", ["run_process", "check_output"])
def test_reject_unsafe_launch(name: str, argv: object, options: dict) -> None:
    """Reject invalid vectors and overrides before calling the backend."""
    with patch("subprocess.Popen") as backend:
        with pytest.raises(ValueError, match=r"expected|forbidden"):
            process[name](argv, **options)
        backend.assert_not_called()


@pytest.mark.parametrize("name", ["run_process", "check_output"])
def test_literal_arguments(name: str) -> None:
    """Preserve path-like objects and binary arguments during policy checks."""
    with patch("subprocess.run") as backend:
        result = process[name](
            (Path("/usr/bin/git"), "cat-file", b"blob", "b" * 40),
            timeout=3,
        )
        options = {"check": False}
        expected = backend.return_value
        if name == "check_output":
            options = {"check": True, "stdout": subprocess.PIPE}
            expected = expected.stdout
        backend.assert_called_once_with(
            ["/usr/bin/git", "cat-file", b"blob", "b" * 40],
            timeout=3,
            shell=False,
            **options,
        )
        assert_that(result, same_instance(expected))


@pytest.mark.parametrize(("text", "empty"), [(True, ""), (False, b"")])
def test_explicit_empty_input(*, text: bool, empty: str | bytes) -> None:
    """An explicit None closes stdin, while an omitted input inherits stdin."""
    with patch("subprocess.run") as backend:
        fixtures["check_output"](
            [sys.executable, "-IB", "-c", EXIT],
            text=text,
            input=None,
        )
        assert_that(backend.call_args.kwargs["input"], equal_to(empty))


def test_child_receives_literal_arguments(tmp_path: Path) -> None:
    """Verify shell syntax, spaces and raw bytes reach the child unchanged."""
    source = (
        "import os, sys; "
        "sys.stdout.buffer.write(bytes([0]).join(map(os.fsencode, sys.argv[1:])))"
    )
    argv = [b"", b"two words", b"$(echo expanded)", b"*", b"$HOME", b"\xff"]
    result = fixtures["check_output"](
        [sys.executable, "-IB", "-c", source, *argv],
        cwd=tmp_path,
        env={},
        timeout=10,
    )
    assert_that(result, equal_to(b"\0".join(argv)))


def test_capture_on_nonzero_exit() -> None:
    """Preserve stdout, stderr and the child exit status on failure."""
    source = EXIT
    with pytest.raises(subprocess.CalledProcessError, match="exit status 7") as raised:
        fixtures["check_output"](
            [sys.executable, "-IB", "-c", source],
            text=True,
            stderr=subprocess.PIPE,
            timeout=10,
        )
    assert_that(raised.value.output, equal_to("out\n"))
    assert_that(raised.value.stderr, equal_to("err\n"))


def test_callable_is_not_a_command() -> None:
    """Never dispatch a caller-provided function as a process backend."""
    with pytest.raises(ValueError, match="expected"):
        process["run_process"](str)


@pytest.mark.parametrize(
    "argv",
    [
        ["/bin/sh", "-c", "echo unsafe"],
        ["/usr/bin/git", "init", "-q"],
        ["/usr/bin/git", "add", "--", "fixture"],
        ["/usr/bin/git", "rev-parse", "--verify", "-q", "HEAD", "--help"],
        ["/opt/homebrew/bin/brew", "upgrade"],
        [sys.executable, "-c", "pass"],
    ],
)
def test_production_rejects_fixture_and_unlisted_commands(argv: list[str]) -> None:
    """Keep fixture commands and arbitrary programs outside production policies."""
    with patch("subprocess.Popen") as backend:
        with pytest.raises(ValueError, match="Unsupported"):
            process["run_process"](argv)
        backend.assert_not_called()


def test_unsupported_process_options() -> None:
    """Reject launch options that could transfer unrelated descriptors."""
    with patch("subprocess.run") as backend:
        with pytest.raises(ValueError, match="forbidden"):
            process["run_process"](
                ["/usr/bin/git", "ls-files", "--stage", "-z"],
                pass_fds=(3,),
            )
        backend.assert_not_called()


def test_scanner_rejects_other_binaries_and_reports() -> None:
    """Reject output redirection and altered Gitleaks argument vectors."""
    root = Path(__file__).resolve().parents[1]
    scanner = runpy.run_path(str(root / "bin/dotfiles-secrets"))
    tool = scanner["scanner"]()
    with patch("subprocess.run") as backend:
        backend.return_value.returncode = 0
        backend.return_value.stderr = b""
        backend.return_value.stdout = b"[]"
        scanner["scan"](tool, str(root), b"synthetic")
        argv = backend.call_args.args[0]
        backend.reset_mock()
        for invalid in (
            ["/other/gitleaks", *argv[1:]],
            [*argv[:-1], "--report-path=other"],
            [arg for arg in argv if arg != "--redact=100"],
        ):
            with pytest.raises(ValueError, match="Unsupported scanner command"):
                process["scan"](invalid)
        backend.assert_not_called()


def test_isolated_worker_argument_contract() -> None:
    """Permit a selected interpreter only with the fixed isolated worker."""
    root = Path(__file__).resolve().parents[1]
    python = Path("/fixture env/bin/python")
    model = Path("/fixture models/model")
    with patch("subprocess.run") as backend:
        process["run_worker"](python, model, check=True)
        backend.assert_called_once_with(
            [str(python), "-IB", str(root / "bin/pii_semantic_worker.py"), str(model)],
            shell=False,
            check=True,
        )
        backend.reset_mock()
        with pytest.raises(ValueError, match="Unsupported worker command"):
            process["run_worker"](python, Path("--help"))
        backend.assert_not_called()


_BATCH = ["cat-file", "--batch"]
_KIND = ["cat-file", "--batch-check=%(objecttype)"]
_REVISIONS = ["rev-list", "--stdin", "--"]
_SHA1 = b"a" * 40
_SHA256 = b"b" * 64


@pytest.mark.parametrize(
    ("args", "data"),
    [
        (_BATCH, b""),
        (_BATCH, _SHA1 + b"\n" + _SHA1 + b"\n"),
        (_KIND, _SHA256 + b"\n"),
        (_REVISIONS, _SHA1 + b"\n"),
        (_REVISIONS, _SHA256 + b"^{commit}.." + _SHA256 + b"\n"),
    ],
)
def test_git_protocols(args: list[str], data: bytes) -> None:
    """Send reviewed records to Git verbatim, separate from the command."""
    argv = ["/usr/bin/git", *args]
    with patch("subprocess.run") as backend:
        process["check_output"](argv, input=data, timeout=4)
        backend.assert_called_once_with(
            argv,
            input=data,
            timeout=4,
            stdout=subprocess.PIPE,
            check=True,
            shell=False,
        )


@pytest.mark.parametrize(
    ("args", "data"),
    [
        (_BATCH, None),
        (_BATCH, _SHA1),
        (_BATCH, _SHA1 + b"\nHEAD\n"),
        (_BATCH, _SHA1 + b"\n\n"),
        (_BATCH, _SHA1 + b"\r\n"),
        (_BATCH, b"\xff\n"),
        (_KIND, _SHA1 + b"\n" + _SHA1 + b"\n"),
        (_REVISIONS, b"--all\n"),
        (_REVISIONS, _SHA1 + b"^{commit}.." + _SHA256 + b"\n"),
        (_REVISIONS, _SHA1 + b"\n--\npath\n"),
    ],
)
def test_invalid_git_input(args: list[str], data: bytes | None) -> None:
    """Reject malformed or inherited requests before Git can read them."""
    with patch("subprocess.run") as backend:
        with pytest.raises(ValueError, match="Unsupported Git input"):
            process["run_process"](["/usr/bin/git", *args], input=data)
        backend.assert_not_called()


@pytest.mark.parametrize(
    "argv",
    [
        ["/usr/bin/git", "rev-parse", "--path-format=absolute", "--show-toplevel"],
        ["/usr/bin/git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        ["/usr/sbin/scutil", "--get", "LocalHostName"],
    ],
)
def test_fixed_commands(argv: list[str]) -> None:
    """Keep each static command behind its original tool policy."""
    tools, nexus = process["tools"], process["nexus"]
    allowed, forbidden = (tools, nexus) if argv[0] == "/usr/bin/git" else (nexus, tools)
    with patch("subprocess.run") as backend:
        with pytest.raises(ValueError, match=r"Unsupported|Invalid"):
            forbidden.run_process(argv)
        backend.assert_not_called()
        allowed.run_process(argv, capture_output=True)
        backend.assert_called_once_with(
            argv,
            check=False,
            shell=False,
            capture_output=True,
        )


def test_status_uses_verified_root() -> None:
    """Use the checked project directory without interpolating it into argv."""
    root = str(process["ROOT"])
    original = ["/usr/bin/git", "-C", root, "status", "--porcelain=v1"]
    with patch("subprocess.run") as backend:
        process["check_output"](original, text=True)
        backend.assert_called_once_with(
            ["/usr/bin/git", "status", "--porcelain=v1"],
            cwd=root,
            stdout=subprocess.PIPE,
            text=True,
            check=True,
            shell=False,
        )
        assert_that(backend.return_value.args, equal_to(original))


@pytest.mark.parametrize(
    "failure",
    [
        subprocess.CalledProcessError(
            128,
            ["/usr/bin/git", "status", "--porcelain=v1"],
        ),
        subprocess.TimeoutExpired(["/usr/bin/git", "status", "--porcelain=v1"], 1),
    ],
)
def test_status_diagnostic(
    failure: subprocess.CalledProcessError | subprocess.TimeoutExpired,
) -> None:
    """Keep the original checkout path in Git failure and timeout diagnostics."""
    original = ["/usr/bin/git", "-C", str(process["ROOT"]), "status", "--porcelain=v1"]
    with (
        patch("subprocess.run", side_effect=failure),
        pytest.raises(type(failure)) as raised,
    ):
        process["check_output"](original, text=True)
    assert_that(raised.value.cmd, equal_to(original))


@pytest.mark.parametrize(
    "args",
    sorted(runpy.run_path(str(process["ROOT"] / "lib/git_commands.py"))["_FIXED"]),
)
def test_every_fixed_git_query_runs_verbatim(args: tuple[str, ...]) -> None:
    """Verify the public runner passes every approved query through unchanged."""
    options = {"capture_output": True}
    if args[0] == "cat-file" or "--stdin" in args:
        options["input"] = _SHA1 + b"\n"
    with patch("subprocess.run") as backend:
        result = process["run_process"](["/usr/bin/git", *args], check=True, **options)
        assert_that(result, same_instance(backend.return_value))
        backend.assert_called_once_with(
            ["/usr/bin/git", *args],
            check=True,
            shell=False,
            **options,
        )


@pytest.mark.parametrize("override", ["args", "executable", "shell", "preexec_fn"])
def test_preparation_cannot_override_launch(override: str) -> None:
    """Recheck launch options even when preparation returns no new command."""

    def policy(_argv: list[str], options: dict) -> None:
        options[override] = True

    runner = process["ProcessRunner"](policy)
    with patch("subprocess.run") as backend:
        with pytest.raises(ValueError, match="forbidden"):
            runner.run_process(["/usr/bin/git", "rev-list", "--all"])
        backend.assert_not_called()


@pytest.mark.parametrize(
    "replacement",
    [
        ["/bin/sh", "-c", "true"],
        ["/usr/bin/git", "status", "--branch"],
        ["git", "status"],
        ["/usr/bin/git", "status\0"],
        [],
    ],
)
def test_invalid_prepared_command(replacement: list[str]) -> None:
    """Block changed executables, malformed arguments and empty commands."""

    def policy(_argv: list[str], _options: dict) -> list[str]:
        return replacement

    runner = process["ProcessRunner"](policy)
    with patch("subprocess.run") as backend:
        with pytest.raises(ValueError, match=r"expected|forbidden"):
            runner.run_process(["/usr/bin/git", "rev-list", "--all"])
        backend.assert_not_called()


def test_standalone_runner_validates_git_stdin() -> None:
    """Constructing a new runner must not drop the Git input policy."""
    runner = process["ProcessRunner"](process["_validate_tool"])
    with patch("subprocess.run") as backend:
        with pytest.raises(ValueError, match="Unsupported Git input"):
            runner.run_process(["/usr/bin/git", *_BATCH], input=b"HEAD\n")
        backend.assert_not_called()
