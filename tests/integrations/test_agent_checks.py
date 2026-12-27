# Copyright (c) 2026 Dotfiles contributors
"""Offline CLI tests with isolated synthetic model settings and fake tools."""

import hashlib
import json
import runpy
import shutil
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


def synthetic_repo(tmp_path: Path) -> Path:
    """Pin the sample only inside a disposable checkout."""
    repo = tmp_path / "repo"
    config = repo / "agent-config"
    for name in (
        "AGENTS.md",
        "skills/arena/SKILL.md",
        "skills/pi-judge/SKILL.md",
        "skills/pi-judge/scripts/judge.py",
    ):
        (config / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "agent-config" / name, config / name)
    for name in ("lib/agent_checks.py", "lib/checked_process.py"):
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, repo / name)
    script = "integrations/tlc/check.py"
    pin = runpy.run_path(str(ROOT / script))["JAR_SHA256"]
    (repo / script).parent.mkdir(parents=True)
    (repo / script).write_text(
        (ROOT / script).read_text().replace(pin, hashlib.sha256(b"sample").hexdigest()),
    )
    return repo


def test_doctor(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
) -> None:
    """Use a synthetic JAR digest only inside the isolated test process."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path))
    repo = synthetic_repo(tmp_path)
    config = repo / "agent-config"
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
    main = runpy.run_path(str(repo / "lib/agent_checks.py"))["main"]
    assert_that(main(args), equal_to(0))
    assert_that(capsys.readouterr().out.count("PASS "), equal_to(11))
    policy.chmod(0o644)
    assert_that(main(args), equal_to(1))
    policy.chmod(0o600)
    policy.write_text(json.dumps({**data["standard"], "max_bytes": 1024}))
    assert_that(main(args), equal_to(1))
    assert_that("FAIL automatic tier keywords", is_in(capsys.readouterr().out))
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


def test_fail_open(monkeypatch: pytest.MonkeyPatch) -> None:
    """Detect a guard that allows unapproved sends without ever launching Pi."""
    script = ROOT / "agent-config/skills/pi-judge/scripts/judge.py"
    gates = runpy.run_path(str(script))["gates"]
    monkeypatch.setitem(gates.__globals__, "allow_send", lambda *_a, **_kw: True)
    assert_that(gates(), equal_to(obj=False))


@pytest.mark.parametrize("extra", [["--self-test"], ["--send", "id"], ["--jar", "x"]])
def test_command(extra: list[str]) -> None:
    """Reject extra arguments even on an approved script."""
    module = runpy.run_path(str(ROOT / "lib/agent_checks.py"))
    for script in module["REPORTS"]:
        args = [sys.executable, "-IB", str(ROOT / script), "--offline-check"]
        module["validate_command"](args, {})
        with pytest.raises(ValueError, match="Unsupported"):
            module["validate_command"]([*args, *extra], {})


@pytest.mark.parametrize(
    ("code", "payload"),
    [
        (0, b'{"Java executable": true}'),
        (0, b'{"Java executable": true, "TLC checksum": 1}'),
        (0, b'{"Java executable": true, "TLC checksum": false}'),
        (2, b"private-error"),
    ],
)
def test_invalid_report(
    tmp_path: Path,
    code: int,
    payload: bytes,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
) -> None:
    """Do not forward untrusted worker output or report partial success."""
    module = runpy.run_path(str(ROOT / "lib/agent_checks.py"))
    result = subprocess.CompletedProcess([], code, payload, b"private-error")
    monkeypatch.setattr(subprocess, "run", lambda *_a, **_kw: result)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setitem(
        module["REPORTS"],
        module["JUDGE"],
        module["REPORTS"][module["TLC"]],
    )
    assert_that(module["main"](["doctor", "--agents"]), equal_to(2))
    output = capsys.readouterr()
    assert_that(output.out, equal_to(""))
    assert_that(
        output.err,
        equal_to("ERROR agent diagnostics incomplete; no repair attempted\n"),
    )
