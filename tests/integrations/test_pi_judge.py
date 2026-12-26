# Copyright (c) 2026 Dotfiles contributors
"""Exercise the standalone judge against a synthetic Pi executable."""

import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest
from hamcrest import assert_that, equal_to

SCRIPT = (
    Path(__file__).resolve().parents[2]
    / "agent-config/skills/pi-judge/scripts/judge.py"
)
DATA = b'{"rubric":"accuracy","candidates":{"A":"first","B":"second"}}'
MODEL = "example/reviewer"
POLICY = {"vendor": "other", "model": MODEL, "max_bytes": 256}
VERDICT = {"winner": "A", "reviews": {"A": "good", "B": "bad"}}


@pytest.fixture
def home(tmp_path: Path) -> Path:
    """Restrict executable discovery to one offline stub."""
    directory = tmp_path / ".config/dotfiles-local-tools"
    directory.mkdir(mode=0o700, parents=True)
    policy = directory / "pi-judge.json"
    policy.write_text(json.dumps(POLICY))
    policy.chmod(0o600)
    pi = tmp_path / "pi"
    pi.write_text(f"""#!{sys.executable} -I
from pathlib import Path
import os
import sys
assert os.environ.get("NODE_USE_SYSTEM_CA") == "1"
home = Path.home()
args = sys.argv[1:]
assert not list(Path.cwd().iterdir())
assert set(['--offline','--no-approve','--no-tools','--no-mcp','--no-extensions',
            '--no-skills','--no-prompt-templates','--no-context-files',
            '--no-session']) <= set(args)
if '--list-models' in args:
    assert not sys.stdin.read()
    (home / 'listed').touch()
    print((home / 'catalog').read_text())
else:
    assert '--print' in args and args[args.index('--model') + 1] == '{MODEL}'
    (home / 'sent').write_bytes(sys.stdin.buffer.read())
    print((home / 'reply').read_text())
failure = home / ('catalog-error' if '--list-models' in args else 'review-error')
if failure.exists():
    print('private diagnostic', failure.read_text(), file=sys.stderr)
    sys.exit(7)
""")
    pi.chmod(0o700)
    (tmp_path / "catalog").write_text("example reviewer 1M")
    (tmp_path / "reply").write_text(json.dumps(VERDICT))
    return tmp_path


def invoke(
    home: Path,
    *args: str,
    payload: bytes = DATA,
    parent: str = "parent",
) -> subprocess.CompletedProcess:
    """Run the public interface without inheriting provider settings."""
    return subprocess.run(  # noqa: S603
        [sys.executable, "-IB", str(SCRIPT), "--parent-vendor", parent, *args],
        env={"HOME": str(home), "PATH": str(home)},
        input=payload,
        check=False,
        capture_output=True,
        timeout=10,
    )


def preview(home: Path) -> str:
    """Check that a preview discloses no candidate text or invokes Pi."""
    result = invoke(home)
    assert_that(result.returncode, equal_to(0))
    assert_that(b"first" in result.stdout, equal_to(obj=False))
    assert_that((home / "listed").exists(), equal_to(obj=False))
    return json.loads(result.stdout)["preview_id"]


def test_review(home: Path) -> None:
    """Only a matching preview allows the exact candidate packet through."""
    result = invoke(home, "--send", preview(home))
    assert_that(result.returncode, equal_to(0))
    assert_that((home / "sent").read_bytes(), equal_to(DATA))
    assert_that(json.loads(result.stdout), equal_to({"model": MODEL, **VERDICT}))


@pytest.mark.parametrize(
    "case",
    ["vendor", "changed", "limit", "model", "mode", "missing", "duplicate", "symlink"],
)
def test_rejected(home: Path, case: str) -> None:
    """Reject invalid packets and policies before running Pi."""
    token = preview(home)
    policy = home / ".config/dotfiles-local-tools/pi-judge.json"
    payload = DATA
    if case == "changed":
        payload += b" "
    if case == "duplicate":
        payload = DATA.replace(b'"B":', b'"A":')
    if case == "limit":
        payload += b" " * 256
    if case == "model":
        policy.write_text(json.dumps({**POLICY, "model": "example/alternate"}))
    if case == "mode":
        policy.chmod(0o644)
    if case == "missing":
        policy.unlink()
    if case == "symlink":
        policy.symlink_to(policy.rename(home / "copy"))
    result = invoke(
        home,
        "--send",
        token,
        payload=payload,
        parent="other" if case == "vendor" else "parent",
    )
    assert_that(result.returncode, equal_to(1))
    assert_that((home / "listed").exists(), equal_to(obj=False))
    assert_that((home / "sent").exists(), equal_to(obj=False))


@pytest.mark.parametrize(
    "case",
    ["fuzzy", "incomplete", "unknown", "malformed"],
)
def test_no_verdict(home: Path, case: str) -> None:
    """Never report partial results or retry another model."""
    if case == "fuzzy":
        (home / "catalog").write_text("example reviewer-plus 1M")
    if case == "incomplete":
        (home / "reply").write_text(json.dumps({"winner": "A", "reviews": {"A": "ok"}}))
    if case == "unknown":
        (home / "reply").write_text(json.dumps({**VERDICT, "winner": "C"}))
    if case == "malformed":
        (home / "reply").write_text("private diagnostic")
    result = invoke(home, "--send", preview(home))
    assert_that(result.returncode, equal_to(1))
    assert_that(result.stdout, equal_to(b""))
    assert_that(b"private" in result.stderr, equal_to(obj=False))
    assert_that((home / "sent").exists(), equal_to(case != "fuzzy"))
    if case == "malformed":
        assert_that(
            result.stderr,
            equal_to(b"Pi review failed (exit 0, invalid JSON). No verdict.\n"),
        )
    if case == "fuzzy":
        assert_that(
            result.stderr,
            equal_to(b"Pi catalog failed (exit 0, model). No verdict.\n"),
        )


@pytest.mark.parametrize(
    ("stage", "diagnostic", "category"),
    [
        ("catalog", "No API key found", "auth"),
        ("review", "401 Unauthorized", "auth"),
        ("review", "403 Forbidden", "permission"),
        ("review", "429 Too Many Requests", "quota"),
        ("review", "Model not found", "model"),
        ("review", "fetch failed", "network"),
        ("review", "SELF_SIGNED_CERT_IN_CHAIN", "TLS"),
        ("review", "Request timed out", "timeout"),
        ("review", "unrecognized issue", "unknown"),
    ],
)
def test_pi_failure(home: Path, stage: str, diagnostic: str, category: str) -> None:
    """Expose only the stage, return code and category, even with valid stdout."""
    (home / f"{stage}-error").write_text(diagnostic)
    result = invoke(home, "--send", preview(home))
    assert_that(result.returncode, equal_to(1))
    assert_that(result.stdout, equal_to(b""))
    assert_that(
        result.stderr,
        equal_to(f"Pi {stage} failed (exit 7, {category}). No verdict.\n".encode()),
    )
    assert_that((home / "sent").exists(), equal_to(stage == "review"))


def test_pi_timeout(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A killed subprocess has no provider exit code or public diagnostic."""
    compare = runpy.run_path(str(SCRIPT))["compare"]
    monkeypatch.setenv("PATH", str(home))
    monkeypatch.setenv("HOME", str(home))
    run = subprocess.run

    def timeout(args: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        if "--print" in args:
            raise subprocess.TimeoutExpired(args, 120, stderr=b"private diagnostic")
        return run(args, **kwargs)

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(
        ValueError,
        match=r"^Pi review failed \(no exit code, timeout\)\. No verdict\.$",
    ):
        compare(MODEL, DATA, {"A", "B"})
