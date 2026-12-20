"""Verify the pinned OpenViking sources and license offline."""

import sys
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ADAPTER = ROOT / "integrations/openviking-mcp-readonly"
# SHA-256 of the upstream bytes, including line endings. Never derive these
# expectations from a local vendor directory during verification.
COMMIT = "831ad81f5838d3502812a48bbec2e1d2930ed13c"
COPYRIGHT = (
    "Copyright © 2026 Volcano Engine (火山引擎) and the OpenViking contributors."
)
MODULE_SHA256 = "a1a269319fc3d6b8a6079f05b9df4befce3c882ffcc2336814c5e567e768788f"
CONFIG_SHA256 = "1896a9998b9b884896a6d5b8e4fd2eb76a7ff90dbdea280942f3f6ea2b9516c4"
CORE_SHA256 = "53896627feadc84327ade0de8637fe3b60a2ad8635da23eb82c5df93c3184a69"
EXPECTED = {
    "LICENSE": "081a54b68d890cdbcfdfb97b79f32504b4ed320f52d5f8abdae806e5cbee2ad6",
    "credentials.mjs": MODULE_SHA256,
    "mcp-proxy-config.mjs": CONFIG_SHA256,
    "mcp-proxy-core.mjs": CORE_SHA256,
    "ov-http.mjs": "dd9b62c2fc1b54c9bccad5c496589b0f1a932cdd6303f695ff3f5d3b4c1ee341",
}


def verify(vendor: Path) -> None:
    """Validate the vendored file set and content hashes."""
    if vendor.is_symlink() or not vendor.is_dir():
        msg = "Expected a regular vendor directory"
        raise SystemExit(msg)
    names = {p.name for p in vendor.iterdir()}
    if names != EXPECTED.keys():
        raise SystemExit(
            "Missing or unexpected vendor entries: "
            + ", ".join(sorted(names ^ EXPECTED.keys())),
        )
    for name, digest in EXPECTED.items():
        path = vendor / name
        if path.is_symlink() or not path.is_file():
            msg = f"Expected a regular file: {name}"
            raise SystemExit(msg)
        if sha256(path.read_bytes()).hexdigest() != digest:
            msg = f"SHA-256 mismatch: {name}"
            raise SystemExit(msg)


def verify_notices(root: Path) -> None:
    """Confirm the required third-party license notices."""
    directory = ADAPTER.relative_to(ROOT)
    upstream = "https://github.com/volcengine/OpenViking"
    checks = {
        root / directory / "UPSTREAM.txt": [
            f"Upstream: {upstream}",
            f"Commit: {COMMIT}",
            "Vendor license: Apache-2.0",
            "examples/memory-plugin-shared/lib/",
            "examples/LICENSE",
        ],
        root / "THIRD_PARTY_NOTICES.md": [
            f"({upstream}/blob/{COMMIT}/examples/LICENSE)",
            "Apache-2.0",
            *(f"({directory.as_posix()}/vendor/{name})" for name in EXPECTED),
        ],
    }
    for path, required in checks.items():
        if path.is_symlink() or not path.is_file():
            msg = f"Expected a regular file: {path.name}"
            raise SystemExit(msg)
        text = path.read_text(encoding="utf-8")
        if not all(token in text for token in (COPYRIGHT, "v0.5.6", *required)):
            msg = f"Check OpenViking provenance in {path.name}"
            raise SystemExit(msg)


if __name__ == "__main__":
    verify(ADAPTER / "vendor")
    verify_notices(ROOT)
    sys.stdout.write(
        "PASS: OpenViking sources, Apache-2.0 license and provenance" + "\n",
    )
