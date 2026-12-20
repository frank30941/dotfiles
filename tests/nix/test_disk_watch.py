# Copyright (c) 2026 frank30941
"""Exercise the collector on synthetic data without reading the real HOME."""

import json
import runpy
import stat
import sys
import tempfile
from pathlib import Path

import pytest
from hamcrest import assert_that, equal_to, greater_than, is_in, not_

run_process = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "fixture_process.py"),
)["run_process"]

SCRIPT = Path(__file__).resolve().parents[2] / "nix/modules/darwin/disk-watch.pl"


def test_report_retains_last_two_samples_and_only_aggregates() -> None:
    """Verify report retains last two samples and only aggregates."""
    with tempfile.TemporaryDirectory() as root:
        home = Path(root)
        (home / "Downloads").mkdir()
        (home / "Downloads/private-example").write_bytes(b"test")
        (home / ".colima").symlink_to(home / "Downloads", target_is_directory=True)
        env = {"HOME": root, "LC_ALL": "C"}
        dest = home / "Library/Application Support/dotfiles/disk-watch/report.json"
        run_process(["/usr/bin/perl", str(SCRIPT)], env=env, check=True)
        old_sample = json.loads(dest.read_text())["samples"][0]
        old_sample["started_utc"] = "2026-01-01T00:00:00Z"
        dest.write_text(json.dumps({"schema": 1, "samples": [old_sample]}))
        run_process(["/usr/bin/perl", str(SCRIPT)], env=env, check=True)
        previous = json.loads(dest.read_text())["samples"]
        assert_that(previous[0], equal_to(old_sample))
        run_process(["/usr/bin/perl", str(SCRIPT)], env=env, check=True)
        raw = dest.read_text()
        report = json.loads(raw)
        assert_that(report["schema"], equal_to(1))
        assert_that(len(report["samples"]), equal_to(2))
        assert_that(report["samples"][0], equal_to(previous[1]))
        for sample in report["samples"]:
            assert_that(sample["available_kib"], greater_than(0))
            assert_that(
                sample["directories"]["downloads"]["state"],
                equal_to("complete"),
            )
            assert_that(
                sample["directories"]["minikube"],
                equal_to({"state": "absent"}),
            )
            assert_that(sample["directories"]["colima"], equal_to({"state": "partial"}))
        assert_that(root, not_(is_in(raw)))
        assert_that("private-example", not_(is_in(raw)))
        assert_that(stat.S_IMODE(dest.stat().st_mode), equal_to(0o600))
        assert_that(
            (home / "Downloads/private-example").read_bytes(),
            equal_to(b"test"),
        )


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, *sys.argv[1:]]))
