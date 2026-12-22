# Copyright (c) 2026 frank30941
"""Synthetic installation layouts and offline scanner reports."""

import json
import runpy
from pathlib import Path

import pytest
from hamcrest import assert_that, equal_to

audit = runpy.run_path(str(Path(__file__).resolve().parents[2] / "bin/check-cve"))


def test_inventory(tmp_path: Path) -> None:
    """Include old kegs and scoped packages once without following links."""
    brew = tmp_path / "brew"
    for path in ("Cellar/tool/1", "Cellar/tool/2", "Caskroom", "bin"):
        (brew / path).mkdir(parents=True)
    tool = tmp_path / "mise/npm-example"
    version = tool / "1.0.0"
    modules = version / "node_modules"
    package = modules / ".mise/id/node_modules/@scope/example"
    package.mkdir(parents=True)
    (package / "package.json").write_text('{"name":"@scope/example","version":"1.0.0"}')
    (modules / "alias").symlink_to(tmp_path)
    (tool / "latest").symlink_to(version)
    (tool / ".mise.backend.toml").write_text('full = "npm:example"')
    rows, owners = audit["inventory"](brew, tool.parent, brew / "bin")
    assert_that(len(rows), equal_to(3))
    expected = {("@scope/example", "1.0.0"): {f"npm:example@{version.name}"}}
    assert_that(owners, equal_to(expected))


def test_osv_coverage() -> None:
    """Do not interpret a dropped package as a clean result."""
    owners = {("example", "1.0.0"): {"tool"}}
    package = {"name": "example", "version": "1.0.0", "ecosystem": "npm"}
    report = {"results": [{"packages": [{"package": package}]}]}
    assert_that(audit["match_report"](report, owners), equal_to([]))
    owners["second", "2.0.0"] = {"other"}
    with pytest.raises(ValueError, match=r"^$"):
        audit["match_report"](report, owners)


@pytest.mark.parametrize(
    ("status", "skipped", "opened", "expected"),
    [
        (0, [], [], 0),
        (0, ["example"], [], 2),
        (1, [], [], 2),
        (1, [], [{"id": "test"}], 1),
    ],
)
def test_brew_coverage(
    tmp_path: Path,
    status: int,
    skipped: list,
    opened: list,
    expected: int,
) -> None:
    """Distinguish patched findings, unsupported targets and failures."""
    data = {
        "findings": [{"vulnerabilities": opened, "patched": [{"id": "fixed"}]}],
        "checked": 1,
        "complete": not skipped,
        "skipped_formulae": skipped,
        "outdated_without_sbom": [],
        "unscanned_formulae": {},
    }
    (tmp_path / "homebrew-vulns.json").write_text(json.dumps(data))
    (tmp_path / "homebrew-vulns.stderr").write_text("")
    (tmp_path / "homebrew-vulns.status").write_text(str(status))
    summary, code = audit["brew_report"](tmp_path, details=False)
    assert_that(code, equal_to(expected))
    assert_that(summary["open"], equal_to(len(opened)))
    assert_that(summary["patched"], equal_to(1))


def test_closure(tmp_path: Path) -> None:
    """Keep output suffixes and reject snapshots for a different system."""
    path = tmp_path / "paths"
    root = Path("/nix/store/" + "a" * 32 + "-system-path")
    dep = "/nix/store/" + "b" * 32 + "-demo-1.2-dev"
    path.write_text(f"{root}\n{dep}\n")
    labels = audit["closure"](path, root)
    assert_that(labels, equal_to(["demo-1.2-dev", "system-path"]))
    path.write_text(dep)
    with pytest.raises(ValueError, match=r"^$"):
        audit["closure"](path, root)


tracker = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "lib/nix_tracker.py"),
)


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("1.9", "matches"),
        ("1.10", "matches"),
        ("1.11", "outside"),
        ("1.9-dev", "unknown"),
        ("1.9.0", "unknown"),
    ],
)
def test_numeric(version: str, expected: str) -> None:
    """A single upstream bound cannot confirm the Darwin build status."""
    check = tracker["numeric_hint"]
    assert_that(check(version, [["affected", "=<1.10"]]), equal_to(expected))
    assert_that(check(version, [["unaffected", "==1.9"]]), equal_to("unknown"))


def test_tracker_snapshot(tmp_path: Path) -> None:
    """Even identical branch versions remain unknown for a local build."""
    snapshot = tmp_path / "page.json"
    item = {
        "id": 1,
        "status": "published",
        "cve_id": "CVE-2025-12345",
        "affected_products": [
            {"name": "Demo", "version_constraints": [["affected", "==1.2"]]},
        ],
        "packages": {
            "demo": {
                "status": "active",
                "package": {
                    "branches": {
                        "master": {"status": "unknown", "version": "1.2"},
                    },
                },
            },
        },
    }
    page = {"count": 2, "results": [item], "next": "https://invalid.example/"}
    snapshot.write_text(json.dumps(page))
    report = tracker["compare"](["demo-1.2", "other"], 1, snapshot, details=True)
    assert_that(report["coverage"], equal_to("partial"))
    assert_that(report["unknown"], equal_to(2))
    assert_that(report["candidate_cves"], equal_to(1))
    assert_that(report["same_version_cves"], equal_to(1))
    assert_that(report["outputs"][1]["status"], equal_to("unknown"))
    page.update(count=1, next=None)
    snapshot.write_text(json.dumps(page))
    report = tracker["compare"](["demo-1.3"], 1, snapshot, details=False)
    assert_that(report["coverage"], equal_to("complete"))
    assert_that(report["same_version_cves"], equal_to(0))
    assert_that(report["status"], equal_to("unknown"))
    snapshot.write_text("invalid")
    report = tracker["compare"](["demo-1.2"], 1, snapshot, details=False)
    assert_that(report["coverage"], equal_to("error"))


def test_duplicate_page() -> None:
    """Detect a moving result set instead of reporting full coverage."""
    page = {"count": 2, "results": [{"id": 1, "status": "published"}]}
    records = {}
    tracker["append_page"](page, 2, records)
    with pytest.raises(ValueError, match=r"^$"):
        tracker["append_page"](page, 2, records)


@pytest.mark.parametrize(
    ("label", "attribute", "version", "deriver", "expected"),
    [
        ("krb5-1.22.3-lib", "krb5", "1.22.3", None, "1.22.3"),
        ("nghttp2-1.70.0-lib", "nghttp2", "1.70.0", None, "1.70.0"),
        ("demo-1.2.3-lib", "demo", "1.2.3", None, "1.2.3-lib"),
        ("demo-1.2.3-lib", "demo", "1.2.3", "demo-1.2.3", "1.2.3"),
        ("demo-1.2.3-lib", "demo", "1.2.3", "other-1.2.3", "1.2.3-lib"),
        ("krb5-1.2-extra", "krb5", "1.2", None, "1.2-extra"),
        ("demo-1.02", "demo", "1.2", None, "1.02"),
    ],
)
def test_output_identity(
    label: str,
    attribute: str,
    version: str,
    deriver: str | None,
    expected: str,
) -> None:
    """Require evidence for an output suffix and compare branch versions literally."""
    entry = {
        "cve": "CVE-2025-12345",
        "via": "attribute",
        "branches": {"master": {"status": "unknown", "version": version}},
    }
    hits = tracker["candidates"](label, {attribute: [entry]}, deriver)
    versions = {hit["matched_version"]: hit["same_version"] for hit in hits}
    original = label.removeprefix(f"{attribute}-")
    branches = {"master": "unknown"} if expected == version else {}
    assert_that(versions, equal_to({original: {}, expected: branches}))


@pytest.mark.parametrize(
    ("label", "product", "attribute", "version"),
    [
        (
            "perl5.42.3-IO-Socket-SSL-2.083",
            "IO-Socket-SSL",
            "perlPackages.IOSocketSSL",
            "2.083",
        ),
        ("perl5.42.3-Clone-0.47", "Clone", "perl5Packages.Clone", "0.47"),
        ("perl5.42.3-CGI-4.70", "CGI", "perlPackages.CGI", "4.70"),
        ("python3-3.14.10", "CPython", "python3", "3.14.10"),
    ],
)
def test_language_packages(
    label: str,
    product: str,
    attribute: str,
    version: str,
) -> None:
    """Match product and Nix attribute names using the package's own version."""
    branches = {"master": {"version": version, "status": "unknown"}}
    item = {
        "cve_id": "CVE-2025-12345",
        "affected_products": [
            {"name": product, "version_constraints": [["affected", f"=={version}"]]},
        ],
        "packages": {
            attribute: {"status": "active", "package": {"branches": branches}},
        },
    }
    hits = tracker["candidates"](label, tracker["index_records"]({1: item}))
    names = {hit["matched_name"].casefold() for hit in hits}
    assert_that(names, equal_to({product.casefold(), attribute.casefold()}))
    assert_that([hit["matched_version"] for hit in hits], equal_to([version, version]))


def test_closure_json(tmp_path: Path) -> None:
    """Keep derivations tied to full paths and check reachability from either root."""
    root = Path("/nix/store/" + "a" * 32 + "-system-path")
    system = root.with_name("b" * 32 + "-darwin-system")
    lib = root.with_name("c" * 32 + "-demo-1.2-lib")
    other = root.with_name("d" * 32 + "-demo-1.2-lib")
    drv = root.with_name("e" * 32 + "-demo-1.2.drv")
    data = {
        str(root): {"references": [str(lib), str(other)]},
        str(lib): {"references": [str(lib)], "deriver": str(drv)},
        str(other): {"references": []},
    }
    path = tmp_path / "closure.json"
    path.write_text(json.dumps(data))
    rows = audit["closure_rows"](path, root, system)
    assert_that(
        rows[:2],
        equal_to([("demo-1.2-lib", "demo-1.2"), ("demo-1.2-lib", None)]),
    )
    data[str(system)] = {"references": [str(root)]}
    path.write_text(json.dumps(data))
    assert_that(len(audit["closure_rows"](path, root, system)), equal_to(4))
    data[str(root)]["references"] = [str(lib)]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match=r"^$"):
        audit["closure_rows"](path, root, system)
    del data[str(lib)]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match=r"^$"):
        audit["closure_rows"](path, root, system)


def test_running_release(tmp_path: Path) -> None:
    """Do not substitute a checkout release for missing or inconsistent metadata."""
    branch = audit["release_branch"]
    assert_that(branch(tmp_path), equal_to(None))
    path = tmp_path / "darwin-version.json"
    data = {"darwinLabel": "26.11.abcdef0", "darwinRevision": "abcdef01" * 5}
    path.write_text(json.dumps(data))
    assert_that(branch(tmp_path), equal_to("release-26.11"))
    data["darwinLabel"] = "26.05.0000000"
    path.write_text(json.dumps(data))
    assert_that(branch(tmp_path), equal_to(None))


def test_release_evidence(tmp_path: Path) -> None:
    """Count aliases once and never inherit an affected status from another branch."""
    page = tmp_path / "page.json"
    cve = "CVE-2025-12345"
    branch = "release-26.11"
    branches = {
        "release-26.05": {"version": "1.2", "status": "affected"},
        branch: {"version": "1.2", "status": "unknown"},
    }
    active = {"status": "active", "package": {"branches": branches}}
    item = {
        "id": 1,
        "status": "published",
        "cve_id": cve,
        "affected_products": [
            {"name": "krb5", "version_constraints": [["affected", "<1.3"]]},
        ],
        "packages": {"krb5": active, "libkrb5": active},
    }
    page.write_text(json.dumps({"count": 1, "next": None, "results": [item]}))
    labels = [("krb5-1.2-lib", "krb5-1.2"), ("krb5-1.2", None)]
    compare = tracker["compare"]
    result = compare(labels, 1, page, details=True, branch=branch)
    assert_that(result["branch_affected_cves"], equal_to(0))
    finding = result["outputs"][0]["assessments"][cve]
    assert_that(finding["version"], equal_to("matches"))
    assert_that(finding["source_status"], equal_to("unknown"))
    result = compare(labels, 1, page, details=True, branch="release-26.05")
    assert_that(result["branch_affected_cves"], equal_to(1))
    finding = result["outputs"][0]["assessments"][cve]
    assert_that(finding["source_status"], equal_to("affected"))
    for key in ("status", "platform", "component", "patch", "actual_use", "exposure"):
        assert_that(finding[key], equal_to("unknown"))
    result = compare(labels, 1, page, details=False)
    assert_that(result["branch_affected_cves"], equal_to(None))
    assert_that("outputs" in result, equal_to(obj=False))


@pytest.mark.parametrize(
    ("patch", "expected"),
    [("absent", "affected"), ("partial", "unknown"), ("complete", "fixed")],
)
def test_build_evidence(patch: str, expected: str) -> None:
    """An incomplete backport cannot establish a fixed or vulnerable build."""
    finding = audit["assessment"](
        "affected",
        version="affected",
        platform="applicable",
        component="present",
        patch=patch,
    )
    assert_that(finding["status"], equal_to(expected))
    assert_that(finding["exposure"], equal_to("unknown"))


def test_exclusion_and_conflicts() -> None:
    """Require a verified exclusion and preserve conflicting upstream signals."""
    assess = audit["assessment"]
    excluded = assess("affected", component="absent")
    assert_that(excluded["status"], equal_to("not_affected"))
    assert_that(assess("patched", patch="reported")["status"], equal_to("unknown"))
    hits = [
        {"cve": "test", "same_version": {"master": value}}
        for value in ("affected", "fixed")
    ]
    result = tracker["assessments"](hits, "master")["test"]
    assert_that(result["source_status"], equal_to("conflict"))
    assert_that(result["status"], equal_to("unknown"))


def test_scanner_signals(tmp_path: Path) -> None:
    """Keep reported fixes and npm advisory matches separate from local verdicts."""
    data = {
        "checked": 1,
        "complete": True,
        "findings": [{"vulnerabilities": [], "patched": [{"id": "test"}]}],
        "skipped_formulae": [],
        "unscanned_formulae": {},
        "outdated_without_sbom": [],
    }
    (tmp_path / "homebrew-vulns.json").write_text(json.dumps(data))
    (tmp_path / "homebrew-vulns.stderr").write_text("")
    (tmp_path / "homebrew-vulns.status").write_text("0")
    brew, code = audit["brew_report"](tmp_path, details=True)
    assert_that(code, equal_to(0))
    patch = brew["assessments"][0]
    assert_that(patch["patch"], equal_to("reported"))
    package = {"name": "demo", "version": "1.0.0", "ecosystem": "npm"}
    item = {"package": package, "groups": [{"ids": ["test"]}]}
    report = {"results": [{"packages": [item]}]}
    npm = audit["match_report"](report, {("demo", "1.0.0"): {"tool"}})
    matched = npm[0]["assessment"]
    assert_that(matched["source_status"], equal_to("matched"))
    for result in (patch, matched):
        assert_that(result["status"], equal_to("unknown"))
        assert_that(result["actual_use"], equal_to("unknown"))
        assert_that(result["exposure"], equal_to("unknown"))


def test_restricted_aliases() -> None:
    """Keep aliases scoped to their package family and preserve version suffixes."""
    identities = tracker["identities"]
    perl = identities("perl5.42.3-IO-Socket-SSL-2.083")
    assert_that(("IO::Socket::SSL", "2.083") in perl, equal_to(obj=True))
    assert_that(("IOSocketSSL", "2.083") in perl, equal_to(obj=False))
    assert_that(identities("other-1.2-lib"), equal_to([("other", "1.2-lib")]))
    labels = identities("krb5-1.2-lib", "unrelated-1.2")
    assert_that(("krb5", "1.2") in labels, equal_to(obj=False))
    assert_that(identities("unversioned"), equal_to([]))
