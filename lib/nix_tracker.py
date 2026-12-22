# Copyright (c) 2026 frank30941
"""Match published Nixpkgs advisories locally without sending store metadata."""

import http.client
import json
import operator
import re
import runpy
import time
from collections import defaultdict
from contextlib import closing
from pathlib import Path

assessment = runpy.run_path(str(Path(__file__).with_name("cve_assessment.py")))[
    "assessment"
]

MAX_BYTES = 8 * 1024 * 1024
HOST = "tracker.security.nixos.org"


def fetch(page: int) -> dict:
    """Only request public numbered pages. Never follow a server-provided URL."""
    with closing(http.client.HTTPSConnection(HOST, timeout=20)) as conn:
        conn.request("GET", f"/api/v1/suggestions?status=published&page={page:d}")
        response = conn.getresponse()
        if response.status != http.client.OK:
            raise OSError
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError
        return json.loads(raw)


def append_page(data: dict, total: int, records: dict) -> None:
    """Reject inconsistent pages without losing earlier results."""
    if not isinstance(total, int) or total < 1 or data["count"] != total:
        raise ValueError
    batch = {}
    for item in data["results"]:
        key = item["id"]
        if item["status"] != "published" or key in records or key in batch:
            raise ValueError
        batch[key] = item
    if not batch or len(records) + len(batch) > total:
        raise ValueError
    records.update(batch)


def read_pages(limit: int, snapshot: Path | None) -> tuple[dict, dict]:
    """Retain verified pages when pagination fails or the result set changes."""
    records = {}
    total = None
    state = "partial"
    for page in range(1, limit + 1):
        try:
            if snapshot is None and page > 1:
                time.sleep(1)
            data = (
                fetch(page) if snapshot is None else json.loads(snapshot.read_bytes())
            )
            if total is None:
                total = data["count"]
            append_page(data, total, records)
            if data["next"] is None:
                state = "complete" if len(records) == total else "inconsistent"
                break
        except (OSError, ValueError, TypeError, KeyError, http.client.HTTPException):
            state = "error"
            break
    return {"coverage": state, "read": len(records), "available": total}, records


def index_records(records: dict) -> dict:
    """Keep product constraints separate from Nix branch metadata."""
    index = defaultdict(list)
    for item in records.values():
        cve = item["cve_id"]
        if not re.fullmatch(r"CVE-\d{4}-\d+", cve):
            raise ValueError
        for product in item["affected_products"]:
            index[product["name"].casefold()].append(
                {
                    "cve": cve,
                    "via": "product",
                    "constraints": product["version_constraints"],
                },
            )
        for attr, info in item["packages"].items():
            if info["status"] == "active":
                index[attr.casefold()].append(
                    {
                        "cve": cve,
                        "via": "attribute",
                        "branches": info["package"]["branches"],
                    },
                )
    return index


OPERATORS = {
    "==": operator.eq,
    "<": operator.lt,
    "=<": operator.le,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
    "=>": operator.ge,
}


def numeric_hint(version: str, constraints: list) -> str:
    """Compare one affected numeric bound only, never infer a fixed build."""
    match constraints:
        case [["affected", str(bound)]]:
            pass
        case _:
            return "unknown"
    parsed = re.fullmatch(r"(==|=<|<=|>=|=>|<|>)([0-9]+(?:[.][0-9]+)*)", bound)
    if not parsed or not re.fullmatch(r"[0-9]+(?:[.][0-9]+)*", version):
        return "unknown"
    op, target = parsed.groups()
    if version.count(".") != target.count("."):
        return "unknown"
    left = tuple(map(int, version.split(".")))
    right = tuple(map(int, target.split(".")))
    return "matches" if OPERATORS[op](left, right) else "outside"


def package_identity(label: str, deriver: str | None = None) -> tuple[str, str]:
    """Only split a known output or one tied to a matching derivation."""
    if deriver is not None:
        if re.fullmatch(re.escape(deriver) + r"-[A-Za-z][A-Za-z0-9_]*", label):
            label = deriver
    elif re.fullmatch(r"(?:krb5|nghttp2)-[0-9]+(?:\.[0-9]+)*-lib", label):
        label = label.removesuffix("-lib")
    match = re.fullmatch(r"(.+?)-(\d.*)", label)
    if not match:
        return label, "unknown"
    return re.sub(r"^perl5(?:\.[0-9]+)+-", "", match[1]), match[2]


def identities(label: str, deriver: str | None = None) -> list[tuple[str, str]]:
    """Retain the original label alongside narrowly scoped search aliases."""
    raw = re.fullmatch(r"(.+?)-(\d.*)", label)
    if not raw:
        return []
    name, version = package_identity(label, deriver)
    if version == "unknown":
        return [raw.groups()]
    names = [name]
    if re.fullmatch(r"perl5(?:\.[0-9]+)+-.+", raw[1]):
        attr = name.replace("-", "")
        names.extend(
            [
                name.replace("-", "::"),
                f"perlPackages.{attr}",
                f"perl5Packages.{attr}",
            ],
        )
    elif name == "krb5":
        names.append("libkrb5")
    elif name == "cups-headers":
        names.append("cups")
    elif name == "python3":
        names.append("CPython")
    pairs = [raw.groups(), *((alias, version) for alias in names)]
    return list(dict.fromkeys(pairs))


def candidates(label: str, index: dict, deriver: str | None = None) -> list:
    """Keep the identity used for each distinct piece of tracker evidence."""
    hits = []
    for name, version in identities(label, deriver):
        for entry in index.get(name.casefold(), []):
            if entry["via"] == "product":
                hit = {
                    **entry,
                    "numeric_bound": numeric_hint(version, entry["constraints"]),
                }
            else:
                branches = {
                    branch: meta["status"]
                    for branch, meta in entry["branches"].items()
                    if meta["version"] == version
                }
                hit = {
                    "cve": entry["cve"],
                    "via": "attribute",
                    "same_version": branches,
                }
            hit.update(matched_name=name, matched_version=version)
            if hit not in hits:
                hits.append(hit)
    return hits


def assessments(hits: list, branch: str | None) -> dict:
    """Aggregate aliases once per output and CVE without mixing releases."""
    grouped = defaultdict(list)
    for hit in hits:
        grouped[hit["cve"]].append(hit)
    results = {}
    for cve, signals in grouped.items():
        states = {
            hit["same_version"][branch]
            for hit in signals
            if branch and branch in hit.get("same_version", {})
        }
        bounds = {
            hit["numeric_bound"]
            for hit in signals
            if hit.get("numeric_bound") in {"matches", "outside"}
        }
        source = next(iter(states), "unknown") if len(states) <= 1 else "conflict"
        hint = next(iter(bounds), "unknown") if len(bounds) <= 1 else "conflict"
        results[cve] = {
            **assessment(source, version=hint),
            "branch_match": bool(states),
        }
    return results


def compare(
    labels: list[str] | list[tuple[str, str | None]],
    limit: int,
    snapshot: Path | None,
    *,
    details: bool,
    branch: str | None = None,
) -> dict:
    """Tracker matches are leads, never proof about the installed Darwin build."""
    summary, records = read_pages(limit, snapshot)
    index = index_records(records)
    output = []
    versions = set()
    leads = set()
    affected = set()
    for row in labels:
        label, drv = (row, None) if isinstance(row, str) else row
        hits = candidates(label, index, drv)
        findings = assessments(hits, branch)
        leads.update(findings)
        versions.update(hit["cve"] for hit in hits if hit.get("same_version"))
        affected.update(
            cve for cve, item in findings.items() if item["source_status"] == "affected"
        )
        output.append(
            {
                "output": label,
                "deriver": drv,
                "status": "unknown",
                "candidates": hits,
                "assessments": findings,
            },
        )
    summary.update(
        status="unknown",
        unknown=len(labels),
        branch=branch or "unknown",
        branch_affected_cves=len(affected) if branch else None,
        candidate_cves=len(leads),
        candidate_outputs=sum(bool(row["candidates"]) for row in output),
        same_version_cves=len(versions),
    )
    if details:
        summary["outputs"] = output
    return summary
