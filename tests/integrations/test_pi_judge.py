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
STANDARD = {"vendor": "other", "model": MODEL}
DEEP = {"vendor": "third", "model": "second/expert"}
POLICY = {**STANDARD, "max_bytes": 256}
TIERS = {
    "standard": STANDARD,
    "deep": DEEP,
    "max_bytes": 256,
    "keywords": {"deep": ["架構"], "dual": ["critical"]},
}
CONFIG = ".config/dotfiles-local-tools/pi-judge.json"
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
import json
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
    assert '--print' in args
    model = args[args.index('--model') + 1]
    with (home / 'sent').open('a') as log:
        print(json.dumps([model, sys.stdin.buffer.read().decode()]), file=log)
    reply = 'deep-reply' if model == '{DEEP["model"]}' else 'reply'
    print((home / reply).read_text())
failure = home / ('catalog-error' if '--list-models' in args else 'review-error')
if failure.exists():
    print('private diagnostic', failure.read_text(), file=sys.stderr)
    sys.exit(7)
""")
    pi.chmod(0o700)
    (tmp_path / "catalog").write_text("example reviewer 1M")
    (tmp_path / "reply").write_text(json.dumps(VERDICT))
    return tmp_path


@pytest.fixture
def tiers(home: Path) -> Path:
    """Provide independent reviewers from two synthetic vendors."""
    (home / CONFIG).write_text(json.dumps(TIERS))
    (home / "catalog").write_text("example reviewer 1M\nsecond expert 1M")
    (home / "deep-reply").write_text(json.dumps(VERDICT))
    return home


def sent(home: Path) -> list[list[str]]:
    """Read every model and packet received by the stub in order."""
    return [json.loads(line) for line in (home / "sent").read_text().splitlines()]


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
    assert_that(sent(home), equal_to([[MODEL, DATA.decode()]]))
    assert_that(json.loads(result.stdout), equal_to({"model": MODEL, **VERDICT}))


@pytest.mark.parametrize(
    "case",
    ["vendor", "changed", "limit", "model", "mode", "missing", "duplicate", "symlink"],
)
def test_rejected(home: Path, case: str) -> None:
    """Reject invalid packets and policies before running Pi."""
    token = preview(home)
    policy = home / CONFIG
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
        compare([MODEL], DATA, {"A", "B"})


@pytest.mark.parametrize(
    ("args", "rubric", "tier", "targets"),
    [
        ([], "accuracy", "standard", [STANDARD]),
        (["--tier", "auto"], "系統架構", "deep", [DEEP]),
        ([], "架構 is CRITICALity", "dual", [STANDARD, DEEP]),
        (["--tier", "standard"], "critical", "standard", [STANDARD]),
        (["--tier", "deep"], "critical", "deep", [DEEP]),
        (["--tier", "dual"], "accuracy", "dual", [STANDARD, DEEP]),
    ],
)
def test_routing(
    tiers: Path,
    args: list[str],
    rubric: str,
    tier: str,
    targets: list[dict],
) -> None:
    """Route by rubric alone and send exactly the previewed packets."""
    payload = json.dumps(
        {
            "rubric": rubric,
            "candidates": {"A": "critical 架構", "B": "second"},
        },
    ).encode()
    result = invoke(tiers, *args, payload=payload)
    assert_that(result.returncode, equal_to(0))
    plan = json.loads(result.stdout)
    assert_that(plan["tier"], equal_to(tier))
    assert_that(plan["targets"], equal_to(targets))
    assert_that(plan["send_count"], equal_to(len(targets)))
    assert_that((tiers / "listed").exists(), equal_to(obj=False))
    assert_that((tiers / "sent").exists(), equal_to(obj=False))
    approval = ["--approve-dual"] if tier == "dual" else []
    result = invoke(
        tiers,
        *args,
        "--send",
        plan["preview_id"],
        *approval,
        payload=payload,
    )
    assert_that(result.returncode, equal_to(0))
    models = [target["model"] for target in targets]
    assert_that(sent(tiers), equal_to([[model, payload.decode()] for model in models]))
    verdicts = [{"model": model, **VERDICT} for model in models]
    expected = (
        {"tier": "dual", "verdicts": verdicts, "agreement": True}
        if tier == "dual"
        else verdicts[0]
    )
    assert_that(json.loads(result.stdout), equal_to(expected))


DUAL = ("--tier", "dual")
APPROVED = (*DUAL, "--approve-dual")


@pytest.fixture
def dual_id(tiers: Path) -> str:
    """Preview both destinations before changing send conditions."""
    return json.loads(invoke(tiers, *DUAL).stdout)["preview_id"]


def test_disagreement(tiers: Path, dual_id: str) -> None:
    """Keep both verdicts without selecting a winner on disagreement."""
    alternate = {"winner": "B", "reviews": {"A": "bad", "B": "good"}}
    (tiers / "deep-reply").write_text(json.dumps(alternate))
    result = invoke(tiers, *APPROVED, "--send", dual_id)
    assert_that(result.returncode, equal_to(0))
    assert_that(
        json.loads(result.stdout),
        equal_to(
            {
                "tier": "dual",
                "verdicts": [
                    {"model": MODEL, **VERDICT},
                    {"model": DEEP["model"], **alternate},
                ],
                "agreement": False,
            },
        ),
    )


@pytest.mark.parametrize("case", ["preview", "unapproved", "single", "changed"])
def test_dual_authorization(tiers: Path, dual_id: str, case: str) -> None:
    """Require explicit approval and a token bound to both destinations."""
    args = [*APPROVED, "--send", dual_id]
    if case == "preview":
        args = list(APPROVED)
    if case == "unapproved":
        args = [*DUAL, "--send", dual_id]
    if case == "single":
        args = [*APPROVED, "--send", preview(tiers)]
    if case == "changed":
        deep = {**DEEP, "model": "second/replacement"}
        (tiers / CONFIG).write_text(json.dumps({**TIERS, "deep": deep}))
    result = invoke(tiers, *args)
    assert_that(result.returncode != 0, equal_to(obj=True))
    assert_that((tiers / "listed").exists(), equal_to(obj=False))
    assert_that((tiers / "sent").exists(), equal_to(obj=False))


@pytest.mark.parametrize("vendor", ["parent", "other"])
def test_dual_vendor(tiers: Path, vendor: str) -> None:
    """Reject a deep reviewer sharing the parent or standard vendor."""
    deep = {**DEEP, "vendor": vendor}
    (tiers / CONFIG).write_text(json.dumps({**TIERS, "deep": deep}))
    result = invoke(tiers, *DUAL)
    assert_that(result.returncode, equal_to(1))
    assert_that((tiers / "sent").exists(), equal_to(obj=False))


def test_missing_deep_model(tiers: Path, dual_id: str) -> None:
    """Verify both models are available before sending the first packet."""
    (tiers / "catalog").write_text("example reviewer 1M\nsecond expert-plus 1M")
    result = invoke(tiers, *APPROVED, "--send", dual_id)
    assert_that(result.returncode, equal_to(1))
    assert_that(result.stdout, equal_to(b""))
    assert_that((tiers / "sent").exists(), equal_to(obj=False))


@pytest.mark.parametrize("failed", ["reply", "deep-reply"])
def test_dual_failure(tiers: Path, dual_id: str, failed: str) -> None:
    """Stop at the first invalid verdict without retries or partial output."""
    (tiers / failed).write_text("private diagnostic")
    result = invoke(tiers, *APPROVED, "--send", dual_id)
    assert_that(result.returncode, equal_to(1))
    assert_that(result.stdout, equal_to(b""))
    assert_that(b"private" in result.stderr, equal_to(obj=False))
    expected = [[MODEL, DATA.decode()]]
    if failed == "deep-reply":
        expected.append([DEEP["model"], DATA.decode()])
    assert_that(sent(tiers), equal_to(expected))


@pytest.mark.parametrize(
    ("rubric", "expected"),
    [("STRASSE.v2", "deep"), ("STRASSE-v2", "standard")],
)
def test_literal_keywords(tiers: Path, rubric: str, expected: str) -> None:
    """Casefold the keywords and rubric while treating punctuation literally."""
    keywords = {"deep": ["Straße.v2"], "dual": ["critical"]}
    (tiers / CONFIG).write_text(json.dumps({**TIERS, "keywords": keywords}))
    result = invoke(tiers, payload=DATA.replace(b"accuracy", rubric.encode()))
    assert_that(result.returncode, equal_to(0))
    assert_that(json.loads(result.stdout)["tier"], equal_to(expected))


@pytest.mark.parametrize("level", ["deep", "dual"])
def test_legacy_policy_never_substitutes_standard(home: Path, level: str) -> None:
    """Missing routes must not silently change the requested destination."""
    result = invoke(home, "--tier", level)
    assert_that(result.returncode, equal_to(1))
    assert_that((home / "listed").exists(), equal_to(obj=False))


@pytest.mark.parametrize("word", ["", "  ", None, 1])
def test_invalid_keyword(tiers: Path, word: object) -> None:
    """Reject accidental catch-all rules before building a preview."""
    rules = {"dual": [word], "deep": []}
    (tiers / CONFIG).write_text(json.dumps({**TIERS, "keywords": rules}))
    result = invoke(tiers)
    assert_that(result.returncode, equal_to(1))
    assert_that(result.stdout, equal_to(b""))


def test_new_routing_invalidates_single_approval(tiers: Path) -> None:
    """An updated local rule cannot increase the number of approved requests."""
    token = preview(tiers)
    rules = {"dual": ["accuracy"], "deep": []}
    (tiers / CONFIG).write_text(json.dumps({**TIERS, "keywords": rules}))
    result = invoke(tiers, "--send", token, "--approve-dual")
    assert_that(result.returncode, equal_to(1))
    assert_that((tiers / "listed").exists(), equal_to(obj=False))


def test_same_model_with_inconsistent_vendor(tiers: Path) -> None:
    """Do not send the same packet twice to one model."""
    deep = {**DEEP, "model": MODEL}
    (tiers / CONFIG).write_text(json.dumps({**TIERS, "deep": deep}))
    result = invoke(tiers, *DUAL)
    assert_that(result.returncode, equal_to(1))
    assert_that(result.stdout, equal_to(b""))
