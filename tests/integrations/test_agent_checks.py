# Copyright (c) 2026 Dotfiles contributors
"""Offline CLI tests with isolated synthetic model settings and fake tools."""

import hashlib
import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest
from hamcrest import assert_that, equal_to, is_in, not_

ROOT = Path(__file__).resolve().parents[2]


def invoke(home: Path, *args: str) -> subprocess.CompletedProcess:
    """Do not inherit the host's executables or profiles."""
    return subprocess.run(  # noqa: S603
        [sys.executable, "-IB", str(ROOT / "bin/dotfiles"), *args],
        capture_output=True,
        text=True,
        check=False,
        env={"HOME": str(home), "PATH": str(home)},
        timeout=10,
    )


@pytest.mark.parametrize(
    ("risks", "expected"),
    [
        ("go-memory", ["go-race"]),
        ("retry interleaving state", ["tlc"]),
        ("integration", ["integration"]),
        ("transaction", ["tlc", "integration"]),
        ("go-memory transaction retry integration", ["go-race", "tlc", "integration"]),
        ("ordinary", ["project-tests"]),
    ],
)
def test_select(tmp_path: Path, risks: str, expected: list[str]) -> None:
    """Selection works even with no installed agents or models."""
    result = invoke(tmp_path, "verify-plan", *risks.split())
    assert_that(result.returncode, equal_to(0))
    assert_that(result.stdout.splitlines(), equal_to(expected))
    assert_that(list(tmp_path.iterdir()), equal_to([]))


@pytest.mark.parametrize("args", [[], ["private-input"], ["ordinary", "retry"]])
def test_bad_plan(tmp_path: Path, args: list[str]) -> None:
    """Reject incomplete classifications without reflecting user input."""
    result = invoke(tmp_path, "verify-plan", *args)
    assert_that(result.returncode, equal_to(2))
    assert_that(result.stdout, equal_to(""))
    assert_that("private-input", not_(is_in(result.stderr)))


def test_doctor(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
) -> None:
    """Use a synthetic JAR digest only inside the isolated test process."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path))
    config = ROOT / "agent-config"
    for name in (".codex", ".pi/agent"):
        folder = tmp_path / name
        folder.mkdir(parents=True)
        (folder / "AGENTS.md").symlink_to(config / "AGENTS.md")
    (tmp_path / ".agents").mkdir()
    (tmp_path / ".agents/skills").symlink_to(config / "skills")
    settings = tmp_path / ".config/dotfiles-local-tools"
    settings.mkdir(mode=0o700, parents=True)
    policy = settings / "pi-judge.json"
    data = {
        "standard": {"model": "example/private-model", "vendor": "other"},
        "deep": {"model": "example/deep", "vendor": "second"},
        "keywords": {"deep": ["private-word"], "dual": ["critical"]},
        "max_bytes": 1024,
    }
    policy.write_text(json.dumps(data))
    policy.chmod(0o600)
    tools = tmp_path / ".local/share/dotfiles/tlc"
    tools.mkdir(parents=True)
    for tool in (tmp_path / "pi", tools / "java"):
        tool.write_text("#!/bin/sh\nexit 7\n")
        tool.chmod(0o700)
    (tools / "tla2tools.jar").write_bytes(b"sample")
    args = ["doctor", "--agents"]
    result = invoke(tmp_path, *args)
    assert_that(result.returncode, equal_to(1))
    assert_that("FAIL TLC checksum", is_in(result.stdout))
    assert_that("private-", not_(is_in(result.stdout + result.stderr)))
    run = runpy.run_path

    def load(path: str) -> dict:
        module = run(path)
        if path.endswith("tlc/check.py"):
            module["JAR_SHA256"] = hashlib.sha256(b"sample").hexdigest()
        return module

    main = run(str(ROOT / "lib/agent_checks.py"))["main"]
    monkeypatch.setattr(runpy, "run_path", load)
    assert_that(main(args), equal_to(0))
    policy.chmod(0o644)
    assert_that(main(args), equal_to(1))
    policy.chmod(0o600)
    data["deep"] = data["standard"]
    policy.write_text(json.dumps(data))
    (tmp_path / ".codex/AGENTS.md").unlink()
    (tmp_path / "pi").unlink()
    (tools / "java").unlink()
    assert_that(main(args), equal_to(1))
    output = capsys.readouterr().out
    for label in ("three tiers", ".codex", "Pi executable", "Java executable"):
        assert_that("FAIL " + label, is_in(output))
    assert_that("private-", not_(is_in(output)))
    assert_that(str(tmp_path), not_(is_in(output)))


def test_fail_open() -> None:
    """Detect a guard that allows unapproved sends without ever launching Pi."""
    gates = runpy.run_path(str(ROOT / "lib/agent_checks.py"))["gates"]
    assert_that(gates({"allow_send": lambda *_a, **_kw: True}), equal_to(obj=False))
